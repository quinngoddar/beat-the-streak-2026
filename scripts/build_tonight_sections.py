"""
Build the two 'tonight' dashboard sections by joining today's slate
(fetch_todays_slate.py output) against our trailing-form models, restricted
to games that haven't started yet (so these are genuinely forward-looking,
not recaps of games already over).

  1. top5_tonight       -- best trailing-PAA hitters in tonight's lineups
  2. worst5_pitchers_tonight -- highest PAA-allowed among tonight's probable starters

Guards against the small-sample rookie trap: a hitter batting .500 in just
30 plate appearances (their entire season so far) is a classic small-sample
fluke -- even a truly average hitter has a real chance of running that hot by
luck alone over so few tries. A trailing-10-game window can never exceed
~40-50 PA on its own, so raising that threshold alone can't fix this; instead
we additionally require a real SEASON-TOTAL PA floor, so someone whose entire
MLB track record so far *is* the trailing window gets excluded regardless of
how hot their rate looks.
"""
from datetime import date

import pandas as pd

from backfit_model import (
    build_trailing_stats, compute_park_factors,
    CONTACT_WEIGHT, CONTACT_QUALITY_WEIGHT, XBA_WEIGHT,
    HARD_HIT_WEIGHT, SWEET_SPOT_WEIGHT, PARK_FACTOR_WEIGHT,
    REST_DAYS_WEIGHT, MIN_REST_DAYS_FOR_PENALTY,
)

NOT_STARTED = {"Pre-Game", "Scheduled", "Warmup"}
MIN_TRAILING_PA = 30
MIN_SEASON_PA = 75
WINDOW = 10


def _build_lineup_pool():
    """Combine tonight's confirmed lineups with a predicted-lineup fallback
    for any team that hasn't posted an official lineup yet. Confirmed always
    wins when available; predicted (each team's most recent game) fills the
    gap and is clearly tagged so the dashboard can flag it as unofficial."""
    confirmed = pd.read_csv("data/todays_lineups.csv")
    confirmed = confirmed[confirmed["status"].isin(NOT_STARTED)].copy()
    confirmed["source"] = "confirmed"

    probables = pd.read_csv("data/todays_probable_pitchers.csv")
    probables = probables[probables["status"].isin(NOT_STARTED)]
    tonight_opponent = probables.drop_duplicates(subset="team").set_index("team")["opponent"]
    tonight_daynight = probables.drop_duplicates(subset="team").set_index("team")["day_night"]
    tonight_opp_pitcher = probables.drop_duplicates(subset="team").set_index("team")["pitcher_id"]
    tonight_is_home = probables.drop_duplicates(subset="team").set_index("team")["is_home"]

    teams_confirmed = set(confirmed["team"].unique())
    teams_tonight = set(probables["team"].unique())
    teams_needing_prediction = teams_tonight - teams_confirmed

    try:
        predicted = pd.read_csv("data/predicted_lineups.csv")
    except FileNotFoundError:
        predicted = pd.DataFrame(columns=confirmed.columns)

    predicted = predicted[predicted["team"].isin(teams_needing_prediction)].copy()
    if len(predicted):
        predicted["opponent"] = predicted["team"].map(tonight_opponent)
        predicted["day_night"] = predicted["team"].map(tonight_daynight)
        # is_home in predicted_lineups.csv reflects that team's MOST RECENT
        # past game, not tonight's -- override with tonight's actual venue,
        # same reasoning as the opponent/day_night overrides above.
        predicted["is_home"] = predicted["team"].map(tonight_is_home)
        predicted["source"] = "predicted"
        predicted["status"] = "Predicted"

    combined_cols = ["game_pk", "game_date", "status", "team", "opponent", "batter_id", "batter_name", "source", "day_night", "is_home"]
    pool = pd.concat([confirmed[combined_cols], predicted.reindex(columns=combined_cols)], ignore_index=True)
    # opposing starter's pitcher_id -- the team's opponent is who they're
    # facing, so look up that opponent's probable pitcher
    pool["opp_pitcher_id"] = pool["opponent"].map(tonight_opp_pitcher)
    pool["home_team"] = pool["team"].where(pool["is_home"], pool["opponent"])
    return pool


def _load_scoring_ingredients():
    """Everything needed to score candidates on more than trailing form alone:
    Savant splits (day/night, platoon, season baseline PAA), advanced quality
    metrics (xBA, K%, BACON/xBACON, hard-hit%, sweet-spot%), their league
    averages, and opposing pitcher profiles (for the platoon lookup)."""
    splits = pd.read_csv("data/batter_savant_splits_2026.csv").rename(columns={"batter": "batter_id"})
    adv = pd.read_csv("data/advanced_batter_metrics_2026.csv").rename(columns={"batter": "batter_id"})
    league_avg = pd.read_csv("data/league_avg_batter_metrics_2026.csv").set_index("metric")["league_avg"]
    pitchers = pd.read_csv("data/pitcher_profiles_2026.csv").rename(columns={"pitcher": "opp_pitcher_id"})
    return splits, adv, league_avg, pitchers


def _compute_composite_scores(candidates: pd.DataFrame) -> pd.DataFrame:
    """Blend trailing form (the anchor) with matchup context and underlying
    quality-of-contact metrics into one score, so Baseball Savant data
    affects which players get picked, not just how we explain the pick.
    Weights are modest by design: trailing form should still dominate, these
    are nudges up or down, not a full re-ranking from scratch."""
    splits, adv, league_avg, pitchers = _load_scoring_ingredients()

    df = candidates.merge(splits, on="batter_id", how="left", suffixes=("", "_split"))
    df = df.merge(adv, on="batter_id", how="left", suffixes=("", "_adv"))
    df = df.merge(pitchers, on="opp_pitcher_id", how="left", suffixes=("", "_pitcher"))

    def day_night_delta(row):
        dn = row.get("day_night")
        if dn not in ("day", "night"):
            return 0.0
        paa_col, pa_col = f"paa_{dn}", f"pa_{dn}"
        if pd.isna(row.get(pa_col)) or row[pa_col] < MIN_SPLIT_PA or pd.isna(row.get("season_paa")):
            return 0.0
        return max(min(row[paa_col] - row["season_paa"], 0.10), -0.10)

    def platoon_delta(row):
        throws = row.get("throws")
        if throws not in ("L", "R"):
            return 0.0
        hand = "LHP" if throws == "L" else "RHP"
        paa_col, pa_col = f"paa_vs_{hand}", f"pa_vs_{hand}"
        if pd.isna(row.get(pa_col)) or row[pa_col] < MIN_SPLIT_PA or pd.isna(row.get("season_paa")):
            return 0.0
        return max(min(row[paa_col] - row["season_paa"], 0.10), -0.10)

    df["day_night_delta"] = df.apply(day_night_delta, axis=1)
    df["platoon_delta"] = df.apply(platoon_delta, axis=1)

    def vs_league(col):
        return (df[col] - league_avg[col]).fillna(0)

    df["contact_bonus"] = CONTACT_WEIGHT * vs_league("contact_rate")
    # BACON and xBACON both measure quality of contact and track each other
    # closely -- averaging them here is equivalent to backfit_model's blended
    # contact_quality metric (vs_league is linear), same fix, same reasoning:
    # carrying them as two separate weighted terms double-counted one signal.
    df["quality_bonus"] = CONTACT_QUALITY_WEIGHT * (vs_league("bacon") + vs_league("xbacon")) / 2
    df["skill_bonus"] = (
        XBA_WEIGHT * vs_league("xba")
        + HARD_HIT_WEIGHT * vs_league("hard_hit_pct")
        + SWEET_SPOT_WEIGHT * vs_league("sweet_spot_pct")
    )
    df["matchup_bonus"] = 0.4 * df["day_night_delta"] + 0.4 * df["platoon_delta"]
    df["park_bonus"] = PARK_FACTOR_WEIGHT * (df["park_factor"] - 1.0).fillna(0)
    # A batter coming off 3+ days without a game measurably underperforms
    # their own trailing rate -- see backfit_model.py for the tested reasoning.
    df["rest_bonus"] = -REST_DAYS_WEIGHT * (df["rest_days"].fillna(1) >= MIN_REST_DAYS_FOR_PENALTY).astype(float)

    # prob_hit_game (not raw trailing_paa) anchors the score -- BTS only
    # needs ONE hit, so a hitter who sees more plate appearances per game has
    # more chances at that one hit even at an identical per-PA rate. See
    # backfit_model.build_trailing_stats for the full reasoning.
    df["composite_score"] = (
        df["prob_hit_game"] + df["matchup_bonus"] + df["contact_bonus"]
        + df["quality_bonus"] + df["skill_bonus"] + df["park_bonus"] + df["rest_bonus"]
    )
    return df


MIN_SPLIT_PA = 20


def build_top5_hitters():
    lineups = _build_lineup_pool()

    raw = pd.read_csv("data/batting_game_logs_2026.csv", parse_dates=["game_date"])
    park_factors = compute_park_factors(raw)
    # park_factors is keyed by Statcast's team abbreviation (e.g. "NYY"), but
    # tonight's schedule/lineups use full team names (e.g. "New York
    # Yankees") -- translate before the lookup.
    team_abbr = pd.read_csv("data/team_abbreviations.csv").set_index("team")["abbreviation"]

    season_pa = raw.groupby("batter")["pa"].sum().rename("season_pa")

    trailing = build_trailing_stats(raw, WINDOW)
    latest = trailing.sort_values(["batter", "game_date"]).groupby("batter").tail(1)
    latest = latest[["batter", "trailing_paa", "trailing_pa", "prob_hit_game", "game_date"]].rename(
        columns={"batter": "batter_id", "game_date": "stats_as_of"}
    )
    latest = latest.merge(season_pa.rename_axis("batter_id"), on="batter_id", how="left")

    joined = lineups.merge(latest, on="batter_id", how="inner")
    joined["park_factor"] = joined["home_team"].map(team_abbr).map(park_factors)
    # Days since this batter's last game, heading into tonight -- knowable
    # in advance, same reasoning/weight as the backtest's rest_bonus.
    joined["rest_days"] = (pd.Timestamp(date.today()) - joined["stats_as_of"]).dt.days
    candidates = joined[
        (joined["trailing_pa"] >= MIN_TRAILING_PA) & (joined["season_pa"] >= MIN_SEASON_PA)
    ].drop_duplicates(subset="batter_id")

    scored = _compute_composite_scores(candidates)
    top5 = scored.sort_values("composite_score", ascending=False).head(5).reset_index(drop=True)
    top5["rank"] = top5.index + 1

    out_cols = [
        "rank", "batter_id", "batter_name", "team", "opponent", "trailing_paa", "trailing_pa",
        "prob_hit_game", "park_factor", "rest_days", "season_pa", "stats_as_of", "source", "day_night",
        "opp_pitcher_id", "composite_score",
        "day_night_delta", "platoon_delta", "matchup_bonus", "contact_bonus", "quality_bonus",
        "skill_bonus", "park_bonus", "rest_bonus",
        "season_paa", "k_pct", "contact_rate", "bacon", "xbacon", "xba", "hard_hit_pct", "sweet_spot_pct",
        "throws", "best_pitch_type", "best_pitch_paa", "best_pitch_pa", "primary_pitch_type", "primary_pitch_pct",
        "paa_day", "paa_night", "pa_day", "pa_night", "paa_vs_LHP", "paa_vs_RHP", "pa_vs_LHP", "pa_vs_RHP",
    ]
    return top5.reindex(columns=out_cols)


def build_worst5_pitchers():
    probables = pd.read_csv("data/todays_probable_pitchers.csv")
    probables = probables[probables["status"].isin(NOT_STARTED)]

    season = pd.read_csv("data/pitcher_season_stats_2026.csv")
    season = season.rename(columns={"pitcher": "pitcher_id"})

    joined = probables.merge(
        season[["pitcher_id", "batters_faced", "hits_allowed", "paa_allowed", "baa"]],
        on="pitcher_id", how="inner",
    )
    joined = joined.drop_duplicates(subset="pitcher_id")
    worst5 = joined.sort_values("paa_allowed", ascending=False).head(5).reset_index(drop=True)
    worst5["rank"] = worst5.index + 1
    return worst5[["rank", "pitcher_id", "pitcher_name", "team", "opponent", "paa_allowed", "baa",
                   "batters_faced", "day_night"]]


def main():
    top5 = build_top5_hitters()
    print("=== Top 5 hit picks tonight ===")
    print(top5.to_string(index=False))
    top5.to_csv("data/top5_tonight.csv", index=False)

    print()
    worst5 = build_worst5_pitchers()
    print("=== Worst 5 starting pitchers tonight ===")
    print(worst5.to_string(index=False))
    worst5.to_csv("data/worst5_pitchers_tonight.csv", index=False)


if __name__ == "__main__":
    main()

"""
Backfit Beat-the-Streak simulation for the 2026 season, inspired by
ryan112358/beat-the-streak's backtesting-framework approach.

Pick rule: each day, among players who played that day, pick whoever has the
best COMPOSITE score -- the same criteria the live "Top 5 tonight" picks use:
trailing PAA anchored by real Baseball Savant quality-of-contact metrics
(xBA, BACON/xBACON, strikeout rate, hard-hit%, sweet-spot%), all computed on
a rolling trailing-10-game basis using ONLY games strictly before that day
(min 20 trailing PA), so no pick ever uses information from the future.

One deliberate simplification vs. the live composite score: the live score
also adds day/night and platoon deltas against that specific night's actual
opposing pitcher. Reconstructing who started every game for every team all
season (and their handedness) just to backtest that one piece isn't worth
the engineering for a retroactive "what would this have looked like"
exercise -- so the backfit uses trailing PAA + the four quality-of-contact
bonuses only (contact rate, BACON/xBACON, xBA, hard-hit%, sweet-spot%). This
is still a genuine backtest for everything it does include: each day's pick
only uses data known strictly before that day.

This is still "backfitting" in spirit -- past performance and quality
metrics, no forecasting signal (matchup, pitcher, park, weather) -- which is
exactly the caveat the assignment asks us to surface: fitting history is not
the same as predicting the future.
"""
from datetime import date, timedelta

import pandas as pd

from fetch_2026_batting_logs import fetch_statcast, HIT_EVENTS, NON_AB_EVENTS

CSV_PATH = "data/batting_game_logs_2026.csv"
LEAGUE_AVG_CSV = "data/league_avg_batter_metrics_2026.csv"
MIN_TRAILING_PA = 20
WINDOW = 10  # established as the best trailing window (see build_tonight_sections.py)

HARD_HIT_THRESHOLD_MPH = 95
SWEET_SPOT_MIN_DEG, SWEET_SPOT_MAX_DEG = 8, 32

# Same weights as build_tonight_sections.py's _compute_composite_scores,
# minus the two matchup-context bonuses (day/night delta, platoon delta)
# that require knowing that day's actual opposing starter -- not
# reconstructable here without pulling season-long probable-starter history.
CONTACT_WEIGHT = 0.15
BACON_WEIGHT = 0.15
XBACON_WEIGHT = 0.15
XBA_WEIGHT = 0.10
HARD_HIT_WEIGHT = 0.05
SWEET_SPOT_WEIGHT = 0.05


def build_trailing_stats(df: pd.DataFrame, window: int | None) -> pd.DataFrame:
    df = df.sort_values(["batter", "game_date"]).copy()
    grp = df.groupby("batter")
    if window is None:
        df["trailing_hits"] = grp["hits"].cumsum() - df["hits"]
        df["trailing_pa"] = grp["pa"].cumsum() - df["pa"]
    else:
        # shift(1) excludes the current game, then roll over the prior `window` games
        shifted_hits = grp["hits"].shift(1)
        shifted_pa = grp["pa"].shift(1)
        df["trailing_hits"] = shifted_hits.groupby(df["batter"]).rolling(window, min_periods=1).sum().reset_index(level=0, drop=True)
        df["trailing_pa"] = shifted_pa.groupby(df["batter"]).rolling(window, min_periods=1).sum().reset_index(level=0, drop=True)
    df["trailing_paa"] = df["trailing_hits"] / df["trailing_pa"]
    return df


def _per_game_advanced_components(pitches: pd.DataFrame) -> pd.DataFrame:
    """Same per-plate-appearance classification as fetch_advanced_metrics.py's
    compute_advanced_metrics(), but grouped by (batter, game_date) instead of
    season-to-date, so the counts can be rolled into a trailing window per day."""
    reg = pitches[pitches["game_type"] == "R"].copy()
    reg["game_date"] = pd.to_datetime(reg["game_date"])
    pa_rows = reg[reg["events"].notna()].copy()

    pa_rows["is_hit"] = pa_rows["events"].isin(HIT_EVENTS).astype(int)
    pa_rows["is_ab"] = (~pa_rows["events"].isin(NON_AB_EVENTS)).astype(int)
    pa_rows["is_k"] = (pa_rows["events"] == "strikeout").astype(int)
    pa_rows["xba_for_ab"] = pa_rows["estimated_ba_using_speedangle"].where(pa_rows["is_ab"] == 1, other=pd.NA)
    pa_rows["xba_for_ab"] = pa_rows["xba_for_ab"].fillna(0).where(pa_rows["is_ab"] == 1)
    pa_rows["is_contact"] = pa_rows["estimated_ba_using_speedangle"].notna().astype(int)

    ab_rows = pa_rows[pa_rows["is_ab"] == 1]
    per_game = ab_rows.groupby(["batter", "game_date"]).agg(
        ab=("is_ab", "sum"), hits=("is_hit", "sum"), xba_sum=("xba_for_ab", "sum"),
    ).reset_index()

    full_pa = pa_rows.groupby(["batter", "game_date"]).agg(
        full_pa=("is_ab", "size"), strikeouts=("is_k", "sum"),
    ).reset_index()

    contact_rows = ab_rows[ab_rows["is_contact"] == 1]
    contact = contact_rows.groupby(["batter", "game_date"]).agg(
        contact_pa=("is_hit", "count"), contact_hits=("is_hit", "sum"),
        xbacon_sum=("estimated_ba_using_speedangle", "sum"),
        hard_hit=("launch_speed", lambda s: (s >= HARD_HIT_THRESHOLD_MPH).sum()),
        sweet_spot=("launch_angle", lambda s: s.between(SWEET_SPOT_MIN_DEG, SWEET_SPOT_MAX_DEG).sum()),
    ).reset_index()

    merged = per_game.merge(full_pa, on=["batter", "game_date"], how="outer")
    merged = merged.merge(contact, on=["batter", "game_date"], how="outer")
    return merged.fillna(0)


def build_trailing_advanced_stats(per_game: pd.DataFrame, window: int) -> pd.DataFrame:
    """Roll the per-game advanced-metric COUNTS (not rates) over the trailing
    window, then derive rates from the rolled counts -- same shift(1)-then-
    rolling-sum pattern as build_trailing_stats, so nothing here ever sees the
    current or a future game."""
    per_game = per_game.sort_values(["batter", "game_date"]).copy()
    count_cols = [
        "ab", "hits", "xba_sum", "full_pa", "strikeouts",
        "contact_pa", "contact_hits", "xbacon_sum", "hard_hit", "sweet_spot",
    ]
    grp = per_game.groupby("batter")
    for col in count_cols:
        shifted = grp[col].shift(1)
        per_game[f"trail_{col}"] = (
            shifted.groupby(per_game["batter"]).rolling(window, min_periods=1).sum().reset_index(level=0, drop=True)
        )

    per_game["xba"] = per_game["trail_xba_sum"] / per_game["trail_ab"]
    per_game["k_pct"] = per_game["trail_strikeouts"] / per_game["trail_full_pa"]
    per_game["contact_rate"] = 1 - per_game["k_pct"]
    per_game["bacon"] = per_game["trail_contact_hits"] / per_game["trail_contact_pa"]
    per_game["xbacon"] = per_game["trail_xbacon_sum"] / per_game["trail_contact_pa"]
    per_game["hard_hit_pct"] = per_game["trail_hard_hit"] / per_game["trail_contact_pa"]
    per_game["sweet_spot_pct"] = per_game["trail_sweet_spot"] / per_game["trail_contact_pa"]

    return per_game[[
        "batter", "game_date", "xba", "k_pct", "contact_rate",
        "bacon", "xbacon", "hard_hit_pct", "sweet_spot_pct",
    ]]


def compute_composite_scores(df: pd.DataFrame, league_avg: pd.Series) -> pd.DataFrame:
    def vs_league(col):
        return (df[col] - league_avg[col]).fillna(0)

    df = df.copy()
    df["contact_bonus"] = CONTACT_WEIGHT * vs_league("contact_rate")
    df["quality_bonus"] = BACON_WEIGHT * vs_league("bacon") + XBACON_WEIGHT * vs_league("xbacon")
    df["skill_bonus"] = (
        XBA_WEIGHT * vs_league("xba")
        + HARD_HIT_WEIGHT * vs_league("hard_hit_pct")
        + SWEET_SPOT_WEIGHT * vs_league("sweet_spot_pct")
    )
    df["composite_score"] = df["trailing_paa"] + df["contact_bonus"] + df["quality_bonus"] + df["skill_bonus"]
    return df


def pick_daily_players(df: pd.DataFrame) -> pd.DataFrame:
    eligible = df[df["trailing_pa"] >= MIN_TRAILING_PA].copy()
    idx = eligible.groupby("game_date")["composite_score"].idxmax()
    picks = eligible.loc[idx].sort_values("game_date").reset_index(drop=True)
    return picks[[
        "game_date", "player_name", "composite_score", "trailing_paa", "trailing_pa",
        "gwh", "hits", "ab",
    ]]


def simulate_streak(picks: pd.DataFrame) -> pd.DataFrame:
    streaks = []
    current = 0
    longest = 0
    for _, row in picks.iterrows():
        if row["gwh"] == 1:
            current += 1
        else:
            current = 0
        longest = max(longest, current)
        streaks.append(current)
    picks = picks.copy()
    picks["streak_after_pick"] = streaks
    picks.attrs["longest_streak"] = longest
    return picks


def find_top_streaks(picks: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """Identify contiguous runs of hits (the actual streaks, not just the
    running counter), with start/end dates and which players carried each
    one -- narrative context for the wall-of-checkmarks chart."""
    picks = picks.reset_index(drop=True)
    run_id = (picks["gwh"] == 0).cumsum()
    streaks = []
    for rid, group in picks[picks["gwh"] == 1].groupby(run_id):
        streaks.append({
            "start_date": group["game_date"].min(),
            "end_date": group["game_date"].max(),
            "length": len(group),
            "players": ", ".join(dict.fromkeys(group["player_name"])),
        })
    result = pd.DataFrame(streaks).sort_values("length", ascending=False).head(top_n).reset_index(drop=True)
    result["rank"] = result.index + 1
    return result[["rank", "start_date", "end_date", "length", "players"]]


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
    league_avg = pd.read_csv(LEAGUE_AVG_CSV).set_index("metric")["league_avg"]

    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)  # pybaseball caches this on disk -- no new network cost

    print(f"Building composite-score backfit picks (trailing {WINDOW}-game window)...")
    df = build_trailing_stats(raw, WINDOW)

    per_game_adv = _per_game_advanced_components(pitches)
    trailing_adv = build_trailing_advanced_stats(per_game_adv, WINDOW)
    df = df.merge(trailing_adv, on=["batter", "game_date"], how="left")
    df = compute_composite_scores(df, league_avg)

    picks = pick_daily_players(df)
    picks = simulate_streak(picks)
    longest = picks.attrs["longest_streak"]

    print(f"\nLongest composite-score backfit streak: {longest} games")
    print("\nAround the longest streak run:")
    end_idx = picks[picks["streak_after_pick"] == longest].index[0]
    start_idx = max(0, end_idx - longest - 2)
    print(picks.iloc[start_idx:end_idx + 1].to_string(index=False))

    picks.to_csv("data/backfit_daily_picks_2026.csv", index=False)
    print(f"\nWrote {len(picks)} rows to data/backfit_daily_picks_2026.csv")

    top_streaks = find_top_streaks(picks)
    print("\nTop streaks:")
    print(top_streaks.to_string(index=False))
    top_streaks.to_csv("data/backfit_top_streaks.csv", index=False)
    print(f"\nWrote {len(top_streaks)} rows to data/backfit_top_streaks.csv")


if __name__ == "__main__":
    main()

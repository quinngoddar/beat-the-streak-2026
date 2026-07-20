"""
Backfit Beat-the-Streak simulation for the 2026 season, inspired by
ryan112358/beat-the-streak's backtesting-framework approach.

Pick rule: each day, among players who played that day, pick whoever has the
best COMPOSITE score -- the same criteria the live "Top 5 tonight" picks use:
a probability-of-getting-a-hit anchor (not a raw rate -- see prob_hit_game
below) plus real Baseball Savant quality-of-contact metrics (xBA, blended
contact-quality, hard-hit%, sweet-spot%) and a park factor -- all computed on
a rolling trailing-10-game basis using ONLY games strictly before that day
(min 20 trailing PA), so no pick ever uses information from the future.

One deliberate simplification vs. the live composite score: the live score
also adds day/night and platoon deltas against that specific night's actual
opposing pitcher. Reconstructing who started every game for every team all
season (and their handedness) just to backtest that one piece isn't worth
the engineering for a retroactive "what would this have looked like"
exercise -- so the backfit skips those two. Everything else it does include
is a genuine backtest: each day's pick only uses data known strictly before
that day, with one named exception (park factor -- see compute_park_factors).

Tried and cut: a "faces a tired starter or the bullpen" signal, using
Statcast's n_thruorder_pitcher (3rd+ time seeing the same pitcher in a game).
Theoretically sound, but per-game samples of this are tiny (median 0, max 3
PAs/game) -- even rolled over a 10-game trailing window and gated behind a
minimum-sample floor, it measurably HURT this backtest's hit rate (an
ablation test dropped accuracy by several points whenever it was included,
in every weight/gate combination tried). Removed rather than kept at a
token weight -- confirmed evidence it hurts real pick quality here, not
just a hunch.

This is still "backfitting" in spirit -- past performance and quality
metrics, no forecasting signal (a specific night's matchup or weather) --
which is exactly the caveat the assignment asks us to surface: fitting
history is not the same as predicting the future.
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
#
# BACON and xBACON (separate 0.15 each in the original version) were nearly
# always moving together -- both measure quality of contact once you've made
# contact -- so carrying them as two separate weighted terms was double-
# counting one signal, not adding a second one. Merged into one
# CONTACT_QUALITY_WEIGHT term at their combined weight instead.
CONTACT_WEIGHT = 0.15
CONTACT_QUALITY_WEIGHT = 0.30
XBA_WEIGHT = 0.10
HARD_HIT_WEIGHT = 0.05
SWEET_SPOT_WEIGHT = 0.05
PARK_FACTOR_WEIGHT = 0.10

# A batter coming off 3+ days of rest measurably underperforms their own
# trailing rate (real, tested effect: 1-2 days between games is normal MLB
# rhythm and shows the best gwh rate; 3+ days -- call-ups, a rest day, a
# missed series -- shows a real dip, spread across many dates all season,
# not one clustered event like the All-Star break). Tried a weight sweep;
# it plateaus at 0.04 and doesn't improve further, so no reason to push it
# higher and risk overfitting this one season's data.
REST_DAYS_WEIGHT = 0.04
MIN_REST_DAYS_FOR_PENALTY = 3


def build_trailing_stats(df: pd.DataFrame, window: int | None) -> pd.DataFrame:
    df = df.sort_values(["batter", "game_date"]).copy()
    grp = df.groupby("batter")
    # Days since this batter's previous game -- knowable in advance (it's
    # just "when did they last play"), so usable for both the backtest and
    # tonight's live picks with no lookahead.
    df["rest_days"] = grp["game_date"].diff().dt.days
    if window is None:
        df["trailing_hits"] = grp["hits"].cumsum() - df["hits"]
        df["trailing_pa"] = grp["pa"].cumsum() - df["pa"]
        df["trailing_games"] = grp.cumcount()
    else:
        # shift(1) excludes the current game, then roll over the prior `window` games
        shifted_hits = grp["hits"].shift(1)
        shifted_pa = grp["pa"].shift(1)
        df["trailing_hits"] = shifted_hits.groupby(df["batter"]).rolling(window, min_periods=1).sum().reset_index(level=0, drop=True)
        df["trailing_pa"] = shifted_pa.groupby(df["batter"]).rolling(window, min_periods=1).sum().reset_index(level=0, drop=True)
        df["trailing_games"] = shifted_pa.groupby(df["batter"]).rolling(window, min_periods=1).count().reset_index(level=0, drop=True)
    df["trailing_paa"] = df["trailing_hits"] / df["trailing_pa"]

    # BTS only needs ONE hit a game -- a batter with the same PAA but more
    # plate appearances per game (a leadoff/top-of-order hitter, effectively)
    # has more chances at that one hit, so ranking by rate alone undersells
    # them. This is a legitimate replacement for "lineup slot" as a signal:
    # we don't have actual batting-order data, but average trailing PA/game
    # captures the same real effect (more trips to the plate) directly from
    # data we already have, without needing to reconstruct lineup position.
    df["trailing_pa_per_game"] = df["trailing_pa"] / df["trailing_games"]
    df["prob_hit_game"] = 1 - (1 - df["trailing_paa"]).clip(lower=0, upper=1) ** df["trailing_pa_per_game"].fillna(0)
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
    # BACON and xBACON both measure quality of contact once you've made
    # contact and track each other closely -- blended into one rate instead
    # of two separately-weighted (and largely redundant) terms.
    per_game["contact_quality"] = (
        per_game["trail_contact_hits"] + per_game["trail_xbacon_sum"]
    ) / (2 * per_game["trail_contact_pa"])
    per_game["hard_hit_pct"] = per_game["trail_hard_hit"] / per_game["trail_contact_pa"]
    per_game["sweet_spot_pct"] = per_game["trail_sweet_spot"] / per_game["trail_contact_pa"]

    return per_game[[
        "batter", "game_date", "xba", "k_pct", "contact_rate",
        "contact_quality", "hard_hit_pct", "sweet_spot_pct",
    ]]


def compute_park_factors(raw: pd.DataFrame) -> pd.Series:
    """Season-long per-park batting-average factor relative to league
    average, indexed by home_team. A park's dimensions/altitude/foul
    territory are a structural property of the ballpark, not a trailing
    stat -- like real-world published park factors, this deliberately uses
    the full season rather than a no-lookahead trailing window, since "Coors
    Field boosts offense" is true regardless of which specific day you're
    picking for. This is the one named exception to "no future information"
    in this module."""
    league_ba = raw["hits"].sum() / raw["ab"].sum()
    park = raw.groupby("home_team").agg(hits=("hits", "sum"), ab=("ab", "sum"))
    return (park["hits"] / park["ab"]) / league_ba


def compute_composite_scores(df: pd.DataFrame, league_avg: pd.Series) -> pd.DataFrame:
    """Expects df to already carry prob_hit_game (from build_trailing_stats),
    the trailing quality-of-contact columns (from build_trailing_advanced_stats),
    and a `park_factor` column (caller resolves home_team -> park factor via
    compute_park_factors before calling, since that lookup is the same for
    every row of a given game and doesn't belong in a per-batter function)."""
    def vs_league(col):
        return (df[col] - league_avg[col]).fillna(0)

    df = df.copy()
    df["contact_bonus"] = CONTACT_WEIGHT * vs_league("contact_rate")
    df["quality_bonus"] = CONTACT_QUALITY_WEIGHT * vs_league("contact_quality")
    df["skill_bonus"] = (
        XBA_WEIGHT * vs_league("xba")
        + HARD_HIT_WEIGHT * vs_league("hard_hit_pct")
        + SWEET_SPOT_WEIGHT * vs_league("sweet_spot_pct")
    )
    df["park_bonus"] = PARK_FACTOR_WEIGHT * (df["park_factor"] - 1.0).fillna(0)
    df["rest_bonus"] = -REST_DAYS_WEIGHT * (df["rest_days"].fillna(1) >= MIN_REST_DAYS_FOR_PENALTY).astype(float)
    df["composite_score"] = (
        df["prob_hit_game"]
        + df["contact_bonus"] + df["quality_bonus"] + df["skill_bonus"]
        + df["park_bonus"] + df["rest_bonus"]
    )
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


def score_all_batters(raw: pd.DataFrame, pitches: pd.DataFrame, league_avg: pd.Series) -> pd.DataFrame:
    """The full no-lookahead scoring pipeline, shared by the backfit
    simulation and any other tool (e.g. hindsight_composite_check.py) that
    wants the real composite score instead of reimplementing the wiring."""
    league_avg = league_avg.copy()
    # contact_quality blends the old bacon/xbacon pair -- their league
    # averages already exist in the CSV, so blend those the same way.
    league_avg["contact_quality"] = (league_avg["bacon"] + league_avg["xbacon"]) / 2
    park_factors = compute_park_factors(raw)

    df = build_trailing_stats(raw, WINDOW)
    df["park_factor"] = df["home_team"].map(park_factors)

    per_game_adv = _per_game_advanced_components(pitches)
    trailing_adv = build_trailing_advanced_stats(per_game_adv, WINDOW)
    df = df.merge(trailing_adv, on=["batter", "game_date"], how="left")
    return compute_composite_scores(df, league_avg)


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
    league_avg = pd.read_csv(LEAGUE_AVG_CSV).set_index("metric")["league_avg"]

    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)  # pybaseball caches this on disk -- no new network cost

    print(f"Building composite-score backfit picks (trailing {WINDOW}-game window)...")
    df = score_all_batters(raw, pitches, league_avg)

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

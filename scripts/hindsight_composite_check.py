"""
One-off analysis: Hindsight 20/20 proves that picking 2 genuinely popular
players a day (searching for whichever pair both got a hit) can clear the
real 57-pick Beat the Streak bar. But that's picking with the benefit of
hindsight -- it doesn't tell us whether OUR actual composite-score model
(trailing form + Baseball Savant quality-of-contact metrics, no lookahead)
would have picked well enough, restricted to that same small popular pool,
to also beat the streak.

This reuses backfit_model.py's exact scoring pipeline (same weights, same
no-lookahead trailing window, same prob_hit_game/park-factor/quality-of-
contact model used for the live Top 5 picks) but restricts the picking pool
to the Hindsight jersey-popularity players instead of the whole league, and
picks the top-2-by-score each day instead of the whole-league top-1.

Window is the last SIM_LOOKBACK_DAYS days (20, not Hindsight's 29) -- a
deliberately shorter, more recent stretch to check the model against.
"""
import pandas as pd

from backfit_model import CSV_PATH, LEAGUE_AVG_CSV, MIN_TRAILING_PA, score_all_batters
from fetch_2026_batting_logs import fetch_statcast
from hindsight_2020 import load_pool
from datetime import date, timedelta

SIM_LOOKBACK_DAYS = 20


def pick_daily_pair(df: pd.DataFrame) -> pd.DataFrame:
    """Among eligible pool players each day, pick the top-2 by composite
    score (no lookahead) -- mirrors backfit_model.py's pick_daily_players,
    but keeps 2 picks/day instead of 1, matching the real BTS rule."""
    eligible = df[df["trailing_pa"] >= MIN_TRAILING_PA].copy()
    # A doubleheader gives a player two rows on the same game_date (same
    # composite score, since the trailing window only looks at prior games)
    # -- collapse to one row per player per day so they can't be picked
    # against themselves, same fix as hindsight_2020.py's doubleheader bug.
    eligible = (
        eligible.groupby(["game_date", "player_name"], as_index=False)
        .agg(composite_score=("composite_score", "first"), gwh=("gwh", "max"))
    )
    rows = []
    for game_date, day_df in eligible.groupby("game_date"):
        top2 = day_df.sort_values("composite_score", ascending=False).head(2)
        if len(top2) < 2:
            continue
        p1, p2 = top2.iloc[0], top2.iloc[1]
        rows.append({
            "game_date": game_date,
            "pick_1": p1["player_name"], "pick_1_score": p1["composite_score"], "pick_1_hit": int(p1["gwh"]),
            "pick_2": p2["player_name"], "pick_2_score": p2["composite_score"], "pick_2_hit": int(p2["gwh"]),
            "both_hit": int(p1["gwh"] == 1 and p2["gwh"] == 1),
        })
    return pd.DataFrame(rows).sort_values("game_date").reset_index(drop=True)


def simulate_streak(picks: pd.DataFrame) -> pd.DataFrame:
    streak, running = 0, []
    for hit in picks["both_hit"]:
        streak = streak + 2 if hit else 0
        running.append(streak)
    picks = picks.copy()
    picks["correct_picks_streak"] = running
    return picks


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
    league_avg = pd.read_csv(LEAGUE_AVG_CSV).set_index("metric")["league_avg"]
    pool = load_pool()

    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)  # pybaseball caches this on disk -- no new network cost

    df = score_all_batters(raw, pitches, league_avg)

    # Restrict to the same popular pool Hindsight 20/20 uses, over the last
    # SIM_LOOKBACK_DAYS days, for a true apples-to-apples comparison.
    df = df[df["player_name"].isin(pool["player_name"])]
    available_dates = sorted(raw["game_date"].dropna().unique())
    cutoff = pd.Timestamp(available_dates[-SIM_LOOKBACK_DAYS])
    df = df[df["game_date"] >= cutoff]

    picks = pick_daily_pair(df)
    picks = simulate_streak(picks)

    total_days = len(picks)
    hit_days = picks["both_hit"].sum()
    longest = picks["correct_picks_streak"].max()
    final = picks["correct_picks_streak"].iloc[-1]

    print(f"Simulated {total_days} days from {picks.game_date.min().date()} to {picks.game_date.max().date()}")
    print(f"Days both picks hit: {hit_days} / {total_days}")
    print(f"Longest correct-picks-in-a-row streak: {longest} (needed: 57)")
    print(f"Final running streak: {final}")
    print()
    print(picks.to_string(index=False))

    picks.to_csv("data/hindsight_composite_check.csv", index=False)
    print(f"\nWrote {len(picks)} rows to data/hindsight_composite_check.csv")


if __name__ == "__main__":
    main()

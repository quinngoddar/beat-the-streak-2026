"""
'Hindsight 20/20' section: show that picking from the simple, obvious
season-long batting-average leaderboard -- no whitelist, no trailing-form
modeling, nothing a casual fan couldn't look up in 10 seconds -- using the
REAL Beat the Streak 2-pick rule (only ONE of your two picks needs to get a
hit that day, not both), would have produced a genuinely good streak over
the last 26 days.

This is the fun, light counterpart to the season-long backfit simulation:
it shows how far "obvious" picks + real BTS rules would have carried you
recently, without needing 100 hours of research.
"""
from datetime import date, timedelta

import pandas as pd

CSV_PATH = "data/batting_game_logs_2026.csv"
LOOKBACK_DAYS = 26
MIN_SEASON_AB = 100
POOL_SIZE = 30


def build_obvious_pool(raw: pd.DataFrame) -> pd.DataFrame:
    season = raw.groupby(["batter", "player_name"]).agg(
        season_hits=("hits", "sum"), season_ab=("ab", "sum")
    ).reset_index()
    season["season_ba"] = season["season_hits"] / season["season_ab"]
    season = season[season["season_ab"] >= MIN_SEASON_AB]
    return season.sort_values("season_ba", ascending=False).head(POOL_SIZE)


def pick_top2_per_day(raw: pd.DataFrame, pool: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    pool_ranked = pool.set_index("batter")["season_ba"]
    window = raw[raw["game_date"] >= cutoff].copy()
    window = window[window["batter"].isin(pool.batter)]
    window["season_ba"] = window["batter"].map(pool_ranked)

    rows = []
    for game_date, day_df in window.groupby("game_date"):
        top2 = day_df.sort_values("season_ba", ascending=False).head(2)
        if len(top2) < 2:
            continue
        p1, p2 = top2.iloc[0], top2.iloc[1]
        either_hit = int(p1["gwh"] == 1 or p2["gwh"] == 1)
        rows.append({
            "game_date": game_date,
            "pick_1": p1["player_name"], "pick_1_hit": int(p1["gwh"]),
            "pick_2": p2["player_name"], "pick_2_hit": int(p2["gwh"]),
            "either_hit": either_hit,
        })
    return pd.DataFrame(rows).sort_values("game_date").reset_index(drop=True)


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
    pool = build_obvious_pool(raw)

    print(f"'Obvious' pool: top {len(pool)} hitters by simple season BA (min {MIN_SEASON_AB} AB)")
    print(pool[["player_name", "season_ba", "season_ab"]].head(10).to_string(index=False))

    cutoff = pd.Timestamp(date.today() - timedelta(days=LOOKBACK_DAYS))
    picks = pick_top2_per_day(raw, pool, cutoff)

    streak, longest, running = 0, 0, []
    for hit in picks["either_hit"]:
        streak = streak + 1 if hit else 0
        longest = max(longest, streak)
        running.append(streak)
    picks["running_streak"] = running

    total_days = len(picks)
    success_days = picks["either_hit"].sum()
    print(f"\nSimulated {total_days} days from {picks.game_date.min().date()} to {picks.game_date.max().date()}")
    print(f"Days at least one pick got a hit: {success_days} / {total_days}")
    print(f"Longest streak (real BTS rule): {longest} games")
    print()
    print(picks.to_string(index=False))

    picks.to_csv("data/hindsight_2020_26d.csv", index=False)
    print(f"\nWrote {len(picks)} rows to data/hindsight_2020_26d.csv")


if __name__ == "__main__":
    main()

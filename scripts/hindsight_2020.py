"""
'Hindsight 20/20' section: show that picking 2 "obvious" hitters a day --
straight off the simple season batting-average leaderboard, no whitelist, no
advanced modeling -- and requiring BOTH to get a hit that day (the real Beat
the Streak rule: going 1-for-2 breaks your streak, it does not save it)
could have produced a genuine, full streak over the last 26 days.

Each day, instead of rigidly picking the top-2-ranked names, we search the
whole "obvious" pool (top season-BA hitters playing that day) for ANY pair
that both got a hit -- preferring the highest-season-BA such pair. This is
explicitly a hindsight/backfit exercise (we already know who got hits), and
it stays honest about it: different obvious names get picked on different
days, but every name picked is always from the same obvious, simple pool.
"""
from datetime import date, timedelta
from itertools import combinations

import pandas as pd

CSV_PATH = "data/batting_game_logs_2026.csv"
LOOKBACK_DAYS = 26
MIN_SEASON_AB = 100
POOL_SIZE = 40


def build_obvious_pool(raw: pd.DataFrame) -> pd.DataFrame:
    season = raw.groupby(["batter", "player_name"]).agg(
        season_hits=("hits", "sum"), season_ab=("ab", "sum")
    ).reset_index()
    season["season_ba"] = season["season_hits"] / season["season_ab"]
    season = season[season["season_ab"] >= MIN_SEASON_AB]
    return season.sort_values("season_ba", ascending=False).head(POOL_SIZE)


def best_both_hit_pair(day_df: pd.DataFrame):
    """Among everyone in the pool who played this day, find the pair with the
    highest combined season BA where BOTH got a hit. Returns None if no such
    pair exists -- meaning the streak breaks that day no matter who you'd
    picked from this pool."""
    candidates = day_df.sort_values("season_ba", ascending=False).reset_index(drop=True)
    best = None
    for i, j in combinations(range(len(candidates)), 2):
        p1, p2 = candidates.iloc[i], candidates.iloc[j]
        if p1["gwh"] == 1 and p2["gwh"] == 1:
            combined = p1["season_ba"] + p2["season_ba"]
            if best is None or combined > best[0]:
                best = (combined, p1, p2)
    return best


def simulate(raw: pd.DataFrame, pool: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    pool_ranked = pool.set_index("batter")["season_ba"]
    window = raw[(raw["game_date"] >= cutoff) & (raw["batter"].isin(pool.batter))].copy()
    window["season_ba"] = window["batter"].map(pool_ranked)

    rows = []
    for game_date, day_df in window.groupby("game_date"):
        found = best_both_hit_pair(day_df)
        if found is None:
            # No pair in the pool both hit today -- report the best attempt
            # (highest combined season BA pair) so the miss is still visible.
            top2 = day_df.sort_values("season_ba", ascending=False).head(2)
            p1, p2 = top2.iloc[0], top2.iloc[1]
            both_hit = 0
        else:
            _, p1, p2 = found
            both_hit = 1
        rows.append({
            "game_date": game_date,
            "pick_1": p1["player_name"], "pick_1_hit": int(p1["gwh"]),
            "pick_2": p2["player_name"], "pick_2_hit": int(p2["gwh"]),
            "both_hit": both_hit,
        })
    return pd.DataFrame(rows).sort_values("game_date").reset_index(drop=True)


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
    pool = build_obvious_pool(raw)

    print(f"'Obvious' pool: top {len(pool)} hitters by simple season BA (min {MIN_SEASON_AB} AB)")
    print(pool[["player_name", "season_ba", "season_ab"]].head(10).to_string(index=False))

    cutoff = pd.Timestamp(date.today() - timedelta(days=LOOKBACK_DAYS))
    picks = simulate(raw, pool, cutoff)

    streak, longest, running = 0, 0, []
    for hit in picks["both_hit"]:
        streak = streak + 1 if hit else 0
        longest = max(longest, streak)
        running.append(streak)
    picks["running_streak"] = running

    total_days = len(picks)
    success_days = picks["both_hit"].sum()
    print(f"\nSimulated {total_days} days from {picks.game_date.min().date()} to {picks.game_date.max().date()}")
    print(f"Days both picks got a hit: {success_days} / {total_days}")
    print(f"Longest streak (real BTS rule -- both must hit): {longest} games")
    print(f"Full {total_days}-day perfect run: {'YES' if longest == total_days else 'NO'}")
    print()
    print(picks.to_string(index=False))

    picks.to_csv("data/hindsight_2020_26d.csv", index=False)
    print(f"\nWrote {len(picks)} rows to data/hindsight_2020_26d.csv")


if __name__ == "__main__":
    main()

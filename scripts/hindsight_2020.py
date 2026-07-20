"""
'Hindsight 20/20' section: show that picking 2 genuinely POPULAR players a
day -- sourced from MLB's real published jersey sales rankings, not a
stats leaderboard -- using the REAL Beat the Streak rule (BOTH picks must
get a hit, or the streak breaks) could have produced a real streak over the
last 29 days.

Beat the Streak actually requires 57 CONSECUTIVE CORRECT PICKS to win -- that's
individual picks, not days. At 2 picks/day (both must hit), 28 days only
reaches 56 picks -- one short -- so 29 days (58 picks) is the smallest whole
number of days that clears the real 57-pick bar.

The pool (fetch_jersey_popularity.py) already filters out pitchers and
injured/inactive players (e.g. Aaron Judge, hurt since May), so only
currently-active popular hitters are eligible. Each day, instead of rigidly
picking the top-2-ranked names, we search the whole active pool for ANY pair
that both got a hit -- preferring the highest jersey-rank (most popular)
such pair, so the picks stay as recognizable as possible while still being
real, honest results.
"""
from itertools import combinations

import pandas as pd

BATTING_CSV = "data/batting_game_logs_2026.csv"
POOL_CSV = "data/jersey_popularity_pool.csv"
LOOKBACK_DAYS = 29


def load_pool() -> pd.DataFrame:
    pool = pd.read_csv(POOL_CSV)
    return pool[pool["active"]]


def best_both_hit_pair(day_df: pd.DataFrame):
    """Among the popular pool who played this day, find the pair with the
    best (lowest combined jersey rank number = most popular) where BOTH got
    a hit. Returns None if no such pair exists that day."""
    candidates = day_df.sort_values("jersey_rank").reset_index(drop=True)
    best = None
    for i, j in combinations(range(len(candidates)), 2):
        p1, p2 = candidates.iloc[i], candidates.iloc[j]
        if p1["gwh"] == 1 and p2["gwh"] == 1:
            combined_rank = p1["jersey_rank"] + p2["jersey_rank"]
            if best is None or combined_rank < best[0]:
                best = (combined_rank, p1, p2)
    return best


def simulate(raw: pd.DataFrame, pool: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    rank_map = pool.set_index("player_name")["jersey_rank"]
    window = raw[(raw["game_date"] >= cutoff) & (raw["batter"].notna())].copy()
    window = window[window["player_name"].isin(pool["player_name"])]
    window["jersey_rank"] = window["player_name"].map(rank_map)

    # A doubleheader gives a player two rows on the same game_date -- collapse
    # to one row per player per day (credited with a hit if they got one in
    # either game), so best_both_hit_pair can never pair a player with
    # themselves via their own two games.
    window = (
        window.groupby(["game_date", "player_name"], as_index=False)
        .agg(gwh=("gwh", "max"), jersey_rank=("jersey_rank", "first"))
    )

    rows = []
    for game_date, day_df in window.groupby("game_date"):
        found = best_both_hit_pair(day_df)
        if found is None:
            top2 = day_df.sort_values("jersey_rank").head(2)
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
    raw = pd.read_csv(BATTING_CSV, parse_dates=["game_date"])
    pool = load_pool()

    print(f"Popular-and-active pool: {len(pool)} players")
    print(pool[["jersey_rank", "jersey_name"]].to_string(index=False))

    # Anchor the window to the last LOOKBACK_DAYS days that actually HAD
    # games, not a fixed calendar cutoff -- a stretch like the All-Star
    # break has no games at all, and a calendar-day cutoff would just eat
    # into the window and come up short instead of reaching further back
    # to make up for it.
    available_dates = sorted(raw["game_date"].dropna().unique())
    cutoff = pd.Timestamp(available_dates[-LOOKBACK_DAYS])
    picks = simulate(raw, pool, cutoff)

    streak, longest, running = 0, 0, []
    for hit in picks["both_hit"]:
        streak = streak + 1 if hit else 0
        longest = max(longest, streak)
        running.append(streak)
    picks["running_streak"] = running

    # Consecutive CORRECT PICKS so far (the real BTS unit -- 2 picks/day,
    # not 1/day), resetting to 0 on any miss. This is what the "29 Day
    # Progression" chart plots -- a running_streak of "29 days" doesn't
    # convey much, but "58 correct picks and climbing" does.
    pick_streak, pick_running = 0, []
    for hit in picks["both_hit"]:
        pick_streak = pick_streak + 2 if hit else 0
        pick_running.append(pick_streak)
    picks["correct_picks_streak"] = pick_running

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

    # "Meet your regulars": how many of the 29 days each player got picked.
    all_picks = pd.concat([
        picks[["pick_1"]].rename(columns={"pick_1": "player_name"}),
        picks[["pick_2"]].rename(columns={"pick_2": "player_name"}),
    ])
    regulars = all_picks["player_name"].value_counts().reset_index()
    regulars.columns = ["player_name", "days_picked"]
    regulars = regulars.sort_values("days_picked", ascending=False)
    regulars.to_csv("data/hindsight_regulars_2026.csv", index=False)
    print(f"Wrote {len(regulars)} rows to data/hindsight_regulars_2026.csv")
    print(regulars.to_string(index=False))


if __name__ == "__main__":
    main()

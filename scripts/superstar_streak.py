"""
'It's That Easy' section: simulate picking 2 recognizable superstars per day
(not whoever is statistically hottest) over the last 26 days, under the
STRICTER rule that BOTH picks must get a hit that day for the streak to
survive (26 days x 2 picks = 52 hits needed for a perfect run).

Uses the same trailing-10-game PAA model as the main backfit, just restricted
to a curated whitelist of household-name players.
"""
from datetime import date, timedelta

import pandas as pd

from backfit_model import build_trailing_stats

CSV_PATH = "data/batting_game_logs_2026.csv"
WINDOW = 10
MIN_TRAILING_PA = 20
LOOKBACK_DAYS = 26

SUPERSTARS = [
    "Shohei Ohtani", "Aaron Judge", "Juan Soto", "Mookie Betts",
    "Ronald Acuña", "Freddie Freeman", "José Ramírez", "Bobby Witt",
    "Julio Rodríguez", "Corbin Carroll", "Gunnar Henderson",
    "Elly De La Cruz", "Kyle Tucker", "Rafael Devers", "Manny Machado",
    "Matt Olson", "Byron Buxton", "Francisco Lindor", "Vladimir Guerrero",
    "Bryce Harper", "Trea Turner",
]


def pick_top2_per_day(df: pd.DataFrame) -> pd.DataFrame:
    eligible = df[
        df["player_name"].isin(SUPERSTARS) & (df["trailing_pa"] >= MIN_TRAILING_PA)
    ].copy()

    rows = []
    for game_date, day_df in eligible.groupby("game_date"):
        top2 = day_df.sort_values("trailing_paa", ascending=False).head(2)
        if len(top2) < 2:
            continue
        p1, p2 = top2.iloc[0], top2.iloc[1]
        both_hit = int(p1["gwh"] == 1 and p2["gwh"] == 1)
        rows.append({
            "game_date": game_date,
            "pick_1": p1["player_name"],
            "pick_1_hit": int(p1["gwh"]),
            "pick_2": p2["player_name"],
            "pick_2_hit": int(p2["gwh"]),
            "both_hit": both_hit,
        })
    return pd.DataFrame(rows).sort_values("game_date").reset_index(drop=True)


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
    df = build_trailing_stats(raw, WINDOW)

    cutoff = pd.Timestamp(date.today() - timedelta(days=LOOKBACK_DAYS))
    df = df[df["game_date"] >= cutoff]

    picks = pick_top2_per_day(df)

    streak = 0
    longest = 0
    running = []
    for hit in picks["both_hit"]:
        streak = streak + 1 if hit else 0
        longest = max(longest, streak)
        running.append(streak)
    picks["running_streak"] = running

    total_days = len(picks)
    perfect_days = picks["both_hit"].sum()
    print(f"Simulated {total_days} days from {picks.game_date.min().date()} to {picks.game_date.max().date()}")
    print(f"Days both superstar picks got a hit: {perfect_days} / {total_days}")
    print(f"Longest run of consecutive 'both hit' days: {longest}")
    print(f"A full 'perfect' {LOOKBACK_DAYS}-day / {LOOKBACK_DAYS*2}-hit run: {'YES' if longest == total_days else 'NO'}")
    print()
    print(picks.to_string(index=False))

    picks.to_csv("data/superstar_streak_26d.csv", index=False)
    print(f"\nWrote {len(picks)} rows to data/superstar_streak_26d.csv")


if __name__ == "__main__":
    main()

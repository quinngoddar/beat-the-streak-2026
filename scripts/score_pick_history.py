"""
Track record scorecard: for every past date we've logged top-5 hit picks
(log_daily_picks.py), check whether they actually got a hit that night,
using our own season batting log as the source of truth. This is what
keeps the dashboard honest -- it answers "has trusting this model actually
been paying off," not just "what does it recommend tonight."

Only pitcher accuracy isn't tracked yet -- that would need a per-game
pitcher log (we only keep season aggregates for pitchers today), so it's a
known gap, not an oversight.
"""
from datetime import date

import pandas as pd

HITTER_HISTORY_PATH = "data/hitter_pick_history.csv"
BATTING_LOG_PATH = "data/batting_game_logs_2026.csv"


def main():
    try:
        history = pd.read_csv(HITTER_HISTORY_PATH, parse_dates=["pick_date"])
    except FileNotFoundError:
        print("No pick history yet -- nothing to score.")
        pd.DataFrame(columns=["pick_date", "rank", "batter_name", "team", "opponent", "hit", "result"]).to_csv(
            "data/pick_track_record.csv", index=False
        )
        return

    today = pd.Timestamp(date.today())
    resolvable = history[history["pick_date"] < today].copy()

    if len(resolvable) == 0:
        print("No resolvable picks yet (all logged picks are for today or later). Check back tomorrow.")
        pd.DataFrame(columns=["pick_date", "rank", "batter_name", "team", "opponent", "hit", "result"]).to_csv(
            "data/pick_track_record.csv", index=False
        )
        return

    raw = pd.read_csv(BATTING_LOG_PATH, parse_dates=["game_date"])
    actual = raw[["batter", "game_date", "gwh"]].rename(columns={"batter": "batter_id", "game_date": "pick_date"})

    scored = resolvable.merge(actual, on=["batter_id", "pick_date"], how="left")
    scored["result"] = scored["gwh"].map({1: "Hit", 0: "No hit"}).fillna("Did not play")
    scored["hit"] = scored["gwh"]

    resolved = scored[scored["result"] != "Did not play"]
    rank1 = resolved[resolved["rank"] == 1]

    print(f"Resolved picks: {len(resolved)} across {resolved['pick_date'].nunique()} nights "
          f"({len(scored) - len(resolved)} were scratched/did-not-play and excluded)")
    if len(rank1):
        rank1_rate = rank1["hit"].mean()
        print(f"#1 pick hit rate: {rank1['hit'].sum():.0f} / {len(rank1)} nights ({rank1_rate:.1%})")
    if len(resolved):
        overall_rate = resolved["hit"].mean()
        print(f"All top-5 picks combined hit rate: {resolved['hit'].sum():.0f} / {len(resolved)} ({overall_rate:.1%})")

    out_cols = ["pick_date", "rank", "batter_name", "team", "opponent", "result", "hit"]
    scored[out_cols].sort_values(["pick_date", "rank"]).to_csv("data/pick_track_record.csv", index=False)
    print("\nWrote data/pick_track_record.csv")


if __name__ == "__main__":
    main()

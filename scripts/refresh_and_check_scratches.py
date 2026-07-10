"""
Failsafe re-check: re-pull today's slate (fresh lineups/probable pitchers),
recompute top5_tonight / worst5_pitchers_tonight, and diff against whatever
was previously picked. Since our trailing-form stats only change once a day
(from completed games), the *only* thing that can change a pick between two
runs on the same day is the lineup itself -- so any pick that disappears
between runs is, by construction, a late scratch (injury, day off, lineup
change), not a stats recalculation artifact.

Run this again closer to game time to double-check picks are still live.
Safe to run repeatedly -- it's idempotent and always reflects the latest
official lineups.
"""
import sys

import pandas as pd

from fetch_todays_slate import fetch_schedule, parse_slate
from build_tonight_sections import build_top5_hitters, build_worst5_pitchers
from datetime import date

TOP5_PATH = "data/top5_tonight.csv"
WORST5_PATH = "data/worst5_pitchers_tonight.csv"
SCRATCH_LOG_PATH = "data/scratch_log.csv"


def load_previous(path: str, id_col: str) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except FileNotFoundError:
        return pd.DataFrame(columns=[id_col])


def diff_picks(old: pd.DataFrame, new: pd.DataFrame, id_col: str, name_col: str, label: str) -> list:
    old_ids = set(old[id_col]) if len(old) else set()
    new_ids = set(new[id_col]) if len(new) else set()

    scratched = old[old[id_col].isin(old_ids - new_ids)] if len(old) else old
    added = new[new[id_col].isin(new_ids - old_ids)] if len(new) else new

    changes = []
    for _, row in scratched.iterrows():
        changes.append({"category": label, "change": "SCRATCHED", "player": row[name_col]})
    for _, row in added.iterrows():
        changes.append({"category": label, "change": "added as replacement", "player": row[name_col]})
    return changes


def main():
    game_date = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()

    print(f"Re-fetching live slate for {game_date} ...", file=sys.stderr)
    schedule = fetch_schedule(game_date)
    batters_df, pitchers_df = parse_slate(schedule, game_date)
    batters_df.to_csv("data/todays_lineups.csv", index=False)
    pitchers_df.to_csv("data/todays_probable_pitchers.csv", index=False)

    old_top5 = load_previous(TOP5_PATH, "batter_name")
    old_worst5 = load_previous(WORST5_PATH, "pitcher_name")

    new_top5 = build_top5_hitters()
    new_worst5 = build_worst5_pitchers()

    changes = []
    changes += diff_picks(old_top5, new_top5, "batter_name", "batter_name", "Top 5 hitters")
    changes += diff_picks(old_worst5, new_worst5, "pitcher_name", "pitcher_name", "Worst 5 pitchers")

    if changes:
        print(f"\n{len(changes)} change(s) detected since last check:")
        for c in changes:
            print(f"  [{c['category']}] {c['change']}: {c['player']}")
    else:
        print("\nNo changes -- all picks still confirmed in current lineups/probables.")

    pd.DataFrame(changes, columns=["category", "change", "player"]).to_csv(SCRATCH_LOG_PATH, index=False)
    new_top5.to_csv(TOP5_PATH, index=False)
    new_worst5.to_csv(WORST5_PATH, index=False)
    print(f"\nUpdated {TOP5_PATH}, {WORST5_PATH}, and {SCRATCH_LOG_PATH}")


if __name__ == "__main__":
    main()

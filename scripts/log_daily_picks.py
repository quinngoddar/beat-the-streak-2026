"""
Append today's top-5 hit picks to a persistent history log, tagged with the
date they were made FOR (tonight's games). This is what the track record
scorecard (score_pick_history.py) scores against once that date's games have
actually happened and been pulled into batting_game_logs_2026.csv.

Safe to run multiple times on the same day -- re-running replaces that day's
entries rather than duplicating them, so a scratch-check update during the
day is reflected correctly.
"""
from datetime import date

import pandas as pd

HITTER_HISTORY_PATH = "data/hitter_pick_history.csv"


def main():
    today = date.today().isoformat()

    top5 = pd.read_csv("data/top5_tonight.csv")
    top5["pick_date"] = today

    try:
        history = pd.read_csv(HITTER_HISTORY_PATH)
        history = history[history["pick_date"] != today]
    except FileNotFoundError:
        history = pd.DataFrame(columns=list(top5.columns))

    history = pd.concat([history, top5], ignore_index=True)
    history.to_csv(HITTER_HISTORY_PATH, index=False)
    print(f"Logged {len(top5)} picks for {today}. History now has {len(history)} total rows "
          f"across {history['pick_date'].nunique()} distinct dates.")


if __name__ == "__main__":
    main()

"""
Append today's 'Gone With The Wind' HR picks to a persistent history log,
tagged with the date they were made FOR. Mirrors log_daily_picks.py's
pattern exactly, so the wind-pick track record can be scored later the
same way the hitter track record is.

Safe to run multiple times on the same day -- re-running replaces that
day's entries rather than duplicating them.
"""
from datetime import date

import pandas as pd

WIND_HISTORY_PATH = "data/wind_pick_history.csv"


def main():
    today = date.today().isoformat()

    winding_up = pd.read_csv("data/winding_up.csv")
    if len(winding_up) == 0:
        print("No wind picks today (no games, or no park cleared the wind/lineup bar) -- nothing to log.")
        return

    winding_up["pick_date"] = today

    try:
        history = pd.read_csv(WIND_HISTORY_PATH)
        history = history[history["pick_date"] != today]
    except FileNotFoundError:
        history = pd.DataFrame(columns=list(winding_up.columns))

    history = pd.concat([history, winding_up], ignore_index=True)
    history.to_csv(WIND_HISTORY_PATH, index=False)
    print(f"Logged {len(winding_up)} wind picks for {today}. History now has {len(history)} total rows "
          f"across {history['pick_date'].nunique()} distinct dates.")


if __name__ == "__main__":
    main()

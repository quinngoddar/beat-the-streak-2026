"""
Append today's 'Gone With The Wind' HR picks to a persistent history log,
tagged with the date they were made FOR. Mirrors log_daily_picks.py's
pattern exactly, so the wind-pick track record can be scored later the
same way the hitter track record is.

Also carries in that night's Kalshi odds (fetch_kalshi_hr_odds.py), logged
at pick time -- odds move, so the price a bet would actually have been
placed at needs to be captured now, not re-fetched after the fact.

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

    try:
        odds = pd.read_csv("data/wind_kalshi_odds.csv")
        winding_up = winding_up.merge(
            odds[["batter_id", "kalshi_ticker", "kalshi_price", "market_found"]],
            on="batter_id", how="left",
        )
    except FileNotFoundError:
        winding_up["kalshi_ticker"] = None
        winding_up["kalshi_price"] = None
        winding_up["market_found"] = False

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

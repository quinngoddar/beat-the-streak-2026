"""
Rough stand-in for teams that don't have an official lineup posted yet for
tonight: pull the last several days of schedule data and take each team's
MOST RECENT confirmed lineup as a "likely regulars" prediction. Clearly
tagged as predicted/unofficial -- lineups shift game to game (rest days,
matchup-based platoons, etc.), but a team's top-of-the-order regulars are
usually stable enough that this is a reasonable stand-in until the real
thing posts.
"""
import sys
from datetime import date, timedelta

import pandas as pd

from fetch_todays_slate import fetch_schedule, parse_slate

LOOKBACK_DAYS = 7


def main():
    today = date.today()
    start = (today - timedelta(days=LOOKBACK_DAYS)).isoformat()
    end = (today - timedelta(days=1)).isoformat()

    print(f"Fetching schedule {start} to {end} to build predicted lineups...", file=sys.stderr)
    schedule = fetch_schedule(start, end)
    batters_df, _ = parse_slate(schedule)

    if len(batters_df) == 0:
        print("No recent lineup data found -- writing empty predicted lineups.", file=sys.stderr)
        predicted = batters_df.assign(source="predicted", as_of_date=pd.NaT)
        predicted.to_csv("data/predicted_lineups.csv", index=False)
        return

    batters_df["game_date"] = pd.to_datetime(batters_df["game_date"])
    latest_date_per_team = batters_df.groupby("team")["game_date"].transform("max")
    predicted = batters_df[batters_df["game_date"] == latest_date_per_team].copy()
    predicted = predicted.drop_duplicates(subset=["team", "batter_id"])
    predicted["source"] = "predicted"
    predicted = predicted.rename(columns={"game_date": "as_of_date"})

    print(f"Predicted lineups for {predicted['team'].nunique()} teams, "
          f"{len(predicted)} total batters, based on each team's most recent game.")
    predicted.to_csv("data/predicted_lineups.csv", index=False)
    print("Wrote data/predicted_lineups.csv")


if __name__ == "__main__":
    main()

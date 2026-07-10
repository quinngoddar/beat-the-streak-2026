"""
Pull game_pk -> day/night classification for the whole 2026 season so far,
straight from MLB's own schedule API (it already tags every game with a
'dayNight' field -- no need to guess from timestamps). This is the join key
that lets us split a batter's stats into day-game vs night-game performance.
"""
import sys
from datetime import date, timedelta

import pandas as pd
import requests

SCHEDULE_URL = "https://statsapi.mlb.com/api/v1/schedule"
SEASON_START = "2026-03-25"


def main():
    end_dt = (date.today() - timedelta(days=1)).isoformat()
    print(f"Fetching schedule {SEASON_START} to {end_dt} for day/night tags...", file=sys.stderr)
    resp = requests.get(SCHEDULE_URL, params={"sportId": 1, "startDate": SEASON_START, "endDate": end_dt}, timeout=60)
    resp.raise_for_status()
    data = resp.json()

    rows = []
    for date_entry in data.get("dates", []):
        for game in date_entry["games"]:
            rows.append({"game_pk": game["gamePk"], "day_night": game.get("dayNight")})

    df = pd.DataFrame(rows).drop_duplicates(subset="game_pk")
    print(f"Fetched day/night tags for {len(df)} games")
    print(df["day_night"].value_counts())

    df.to_csv("data/game_daynight_2026.csv", index=False)
    print("\nWrote data/game_daynight_2026.csv")


if __name__ == "__main__":
    main()

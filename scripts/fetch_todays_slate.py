"""
Pull today's MLB schedule from the official Stats API, with probable starting
pitchers and (when posted) confirmed starting lineups. This is what powers
the "top 5 hit picks tonight" and "worst 3 starting pitchers tonight" sections
-- our Statcast pull only covers completed games through yesterday, so today's
slate needs a separate, forward-looking source.

Player IDs here (MLBAM) match the 'batter'/'pitcher' ID system already used
in our Statcast data, so joining against our trailing-stats models is a
straight ID match, no name-matching needed.
"""
import sys
from datetime import date

import pandas as pd
import requests

SCHEDULE_URL = "https://statsapi.mlb.com/api/v1/schedule"


def fetch_schedule(start_date: str, end_date: str | None = None) -> dict:
    params = {
        "sportId": 1, "date": start_date, "hydrate": "probablePitcher,lineups",
    }
    if end_date is not None:
        params = {"sportId": 1, "startDate": start_date, "endDate": end_date, "hydrate": "probablePitcher,lineups"}
    resp = requests.get(SCHEDULE_URL, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def parse_slate(schedule: dict, game_date: str | None = None):
    """Parse a schedule response, which may span one date (today) or a range.
    `game_date` is only used as a fallback if a date entry is missing its own
    `date` field; normally each entry's own date is used, which is what makes
    range queries (for building predicted lineups from recent games) work."""
    batters, pitchers = [], []
    batter_cols = ["game_pk", "game_date", "status", "team", "opponent", "batter_id", "batter_name", "position", "day_night", "is_home"]
    pitcher_cols = ["game_pk", "game_date", "status", "team", "opponent", "pitcher_id", "pitcher_name", "day_night", "is_home"]

    dates = schedule.get("dates", [])
    if not dates:
        return pd.DataFrame(batters, columns=batter_cols), pd.DataFrame(pitchers, columns=pitcher_cols)

    for date_entry in dates:
        entry_date = date_entry.get("date", game_date)
        for game in date_entry["games"]:
            game_pk = game["gamePk"]
            status = game["status"]["detailedState"]
            day_night = game.get("dayNight")
            for side in ("home", "away"):
                team = game["teams"][side]["team"]["name"]
                opponent = game["teams"]["away" if side == "home" else "home"]["team"]["name"]

                is_home = side == "home"

                pp = game["teams"][side].get("probablePitcher")
                if pp:
                    pitchers.append({
                        "game_pk": game_pk, "game_date": entry_date, "status": status,
                        "team": team, "opponent": opponent,
                        "pitcher_id": pp["id"], "pitcher_name": pp["fullName"], "day_night": day_night,
                        "is_home": is_home,
                    })

                lineup_key = f"{side}Players"
                for player in game.get("lineups", {}).get(lineup_key, []):
                    batters.append({
                        "game_pk": game_pk, "game_date": entry_date, "status": status,
                        "team": team, "opponent": opponent,
                        "batter_id": player["id"], "batter_name": player["fullName"],
                        "position": player.get("primaryPosition", {}).get("abbreviation", ""),
                        "day_night": day_night, "is_home": is_home,
                    })

    return pd.DataFrame(batters, columns=batter_cols), pd.DataFrame(pitchers, columns=pitcher_cols)


def main():
    game_date = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()
    schedule = fetch_schedule(game_date)
    batters_df, pitchers_df = parse_slate(schedule, game_date)

    print(f"Games found for {game_date}: {pitchers_df['game_pk'].nunique() if len(pitchers_df) else 0}")
    print(f"Probable pitchers: {len(pitchers_df)}")
    print(f"Lineup batters posted: {len(batters_df)}")

    batters_df.to_csv("data/todays_lineups.csv", index=False)
    pitchers_df.to_csv("data/todays_probable_pitchers.csv", index=False)
    print("\nWrote data/todays_lineups.csv and data/todays_probable_pitchers.csv")

    if len(pitchers_df):
        print("\nProbable pitchers:")
        print(pitchers_df[["team", "opponent", "pitcher_name", "status"]].to_string(index=False))


if __name__ == "__main__":
    main()

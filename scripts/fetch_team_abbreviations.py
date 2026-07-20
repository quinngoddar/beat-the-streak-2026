"""
Map full team name (used throughout the MLB Stats API -- schedule,
lineups, probable pitchers) to the short abbreviation Statcast's
home_team/away_team columns use (e.g. "New York Yankees" -> "NYY"). Needed
to look up a game's park factor (computed from batting_game_logs_2026.csv,
keyed by abbreviation) starting from tonight's slate (keyed by full name).
"""
import pandas as pd
import requests

TEAMS_URL = "https://statsapi.mlb.com/api/v1/teams"


def fetch_team_abbreviations() -> pd.DataFrame:
    resp = requests.get(TEAMS_URL, params={"sportId": 1}, timeout=30)
    resp.raise_for_status()
    teams = resp.json()["teams"]
    return pd.DataFrame([{"team": t["name"], "abbreviation": t["abbreviation"]} for t in teams])


def main():
    df = fetch_team_abbreviations()
    df.to_csv("data/team_abbreviations.csv", index=False)
    print(f"Wrote {len(df)} rows to data/team_abbreviations.csv")


if __name__ == "__main__":
    main()

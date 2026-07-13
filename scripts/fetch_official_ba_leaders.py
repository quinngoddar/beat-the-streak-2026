"""
Pull MLB's own official season batting-average leaders directly from the
MLB Stats API -- the same source ESPN/MLB.com leaderboards use -- instead of
recomputing "who qualifies" ourselves.

Our own from-scratch Statcast aggregation (season_player_summary_2026) was
producing BA values a few points off the real numbers for some players
(a data-completeness gap in our own pull, not a qualification-rule issue --
some players matched exactly, others were off by up to a dozen points). For
the one section of the dashboard that gets directly eyeballed against a real
public leaderboard, we use MLB's own numbers as ground truth for rank/BA and
just attach our own PAA metric on top, joined by MLBAM player ID (the same
ID system Statcast's "batter" column uses).
"""
import sys

import pandas as pd
import requests

LEADERS_URL = "https://statsapi.mlb.com/api/v1/stats/leaders"
TEAMS_URL = "https://statsapi.mlb.com/api/v1/teams"
SEASON = "2026"
LIMIT = 25


def fetch_official_leaders() -> pd.DataFrame:
    resp = requests.get(LEADERS_URL, params={
        "leaderCategories": "battingAverage",
        "season": SEASON,
        "sportId": 1,
        "statGroup": "hitting",
        "limit": LIMIT,
    }, timeout=30)
    resp.raise_for_status()
    leaders = resp.json()["leagueLeaders"][0]["leaders"]

    rows = [{
        "rank": l["rank"],
        "batter": l["person"]["id"],
        "player_name": l["person"]["fullName"],
        "team_id": l["team"]["id"],
        "BA": float(l["value"]),
    } for l in leaders]
    return pd.DataFrame(rows)


def fetch_team_abbreviations() -> pd.DataFrame:
    resp = requests.get(TEAMS_URL, params={"sportId": 1}, timeout=30)
    resp.raise_for_status()
    teams = resp.json()["teams"]
    return pd.DataFrame([{"team_id": t["id"], "team": t["abbreviation"]} for t in teams])


def main():
    leaders = fetch_official_leaders()
    teams = fetch_team_abbreviations()
    leaders = leaders.merge(teams, on="team_id", how="left")

    logs = pd.read_csv("data/batting_game_logs_2026.csv")
    our_stats = logs.groupby("batter").agg(
        hits=("hits", "sum"), ab=("ab", "sum"), pa=("pa", "sum"), games=("game_pk", "nunique"),
    ).reset_index()
    our_stats["PAA"] = our_stats["hits"] / our_stats["pa"]

    result = leaders.merge(our_stats[["batter", "pa", "games", "PAA"]], on="batter", how="left")
    result = result.sort_values("rank").reset_index(drop=True)

    missing = result[result["PAA"].isna()]
    if len(missing):
        print(
            f"Warning: {len(missing)} official leader(s) not found in our own batting logs "
            f"(PAA will be blank for these): {', '.join(missing['player_name'])}",
            file=sys.stderr,
        )

    result = result[["rank", "player_name", "team", "BA", "PAA", "pa", "games"]]
    result.to_csv("data/official_ba_leaders_2026.csv", index=False)
    print(f"Wrote {len(result)} rows to data/official_ba_leaders_2026.csv")
    print(result.to_string(index=False))


if __name__ == "__main__":
    main()

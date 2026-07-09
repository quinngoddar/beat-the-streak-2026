"""
'Popular players' pool sourced from MLB's actual published jersey sales
rankings (Nike jerseys via the Fanatics/MLBShop network) -- not a live daily
API (no such feed exists publicly; MLB/Fanatics only publish these rankings
periodically), so this list needs to be manually re-checked/updated when a
newer ranking is published, by editing JERSEY_TOP20 below.

Source: https://www.cbssports.com/mlb/betting/mlb-top-selling-dodgers-dominate-shohei-ohtani/
Published: 2026-03-26. Covers sales since the end of the 2025 World Series.

Cross-references against our own game logs to flag which of these popular
players are actually active/playing recently -- pitchers (who never bat)
and long-term-inactive players (injuries, etc.) get filtered out
automatically, which is exactly the buffer this section needs: e.g. Aaron
Judge (jersey rank #3) has 0 games in the last 26 days here.
"""
from datetime import date, timedelta

import pandas as pd

CSV_PATH = "data/batting_game_logs_2026.csv"
LOOKBACK_DAYS = 26
MIN_RECENT_GAMES = 5  # must have actually played recently to count as "active"

SOURCE_URL = "https://www.cbssports.com/mlb/betting/mlb-top-selling-dodgers-dominate-shohei-ohtani/"
PUBLISHED_DATE = "2026-03-26"

# (jersey rank, jersey-list name, dataset player_name -- None if pitcher/non-batter)
JERSEY_TOP20 = [
    (1, "Shohei Ohtani", "Shohei Ohtani"),
    (2, "Yoshinobu Yamamoto", None),  # pitcher, never bats
    (3, "Aaron Judge", "Aaron Judge"),
    (4, "Cal Raleigh", "Cal Raleigh"),
    (5, "Mookie Betts", "Mookie Betts"),
    (6, "Nolan Arenado", "Nolan Arenado"),
    (7, "Freddie Freeman", "Freddie Freeman"),
    (8, "Pete Alonso", "Pete Alonso"),
    (9, "Roman Anthony", "Roman Anthony"),
    (10, "Pete Crow-Armstrong", "Pete Crow-Armstrong"),
    (11, "Kyle Schwarber", "Kyle Schwarber"),
    (12, "Kike Hernandez", "Enrique Hernández"),
    (13, "Bryce Harper", "Bryce Harper"),
    (14, "Juan Soto", "Juan Soto"),
    (15, "Vladimir Guerrero Jr.", "Vladimir Guerrero"),
    (16, "Francisco Lindor", "Francisco Lindor"),
    (17, "Ronald Acuna Jr.", "Ronald Acuña"),
    (18, "Paul Skenes", None),  # pitcher, never bats
    (19, "Josh Naylor", "Josh Naylor"),
    (20, "Christian Yelich", "Christian Yelich"),
]


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
    cutoff = pd.Timestamp(date.today() - timedelta(days=LOOKBACK_DAYS))

    rows = []
    for jersey_rank, jersey_name, dataset_name in JERSEY_TOP20:
        if dataset_name is None:
            rows.append({
                "jersey_rank": jersey_rank, "jersey_name": jersey_name,
                "player_name": None, "is_batter": False,
                "recent_games": 0, "season_games": 0, "active": False,
            })
            continue
        sub = raw[raw["player_name"] == dataset_name]
        recent = sub[sub["game_date"] >= cutoff]
        rows.append({
            "jersey_rank": jersey_rank, "jersey_name": jersey_name,
            "player_name": dataset_name, "is_batter": True,
            "recent_games": len(recent), "season_games": len(sub),
            "active": len(recent) >= MIN_RECENT_GAMES,
        })

    pool = pd.DataFrame(rows)
    pool["source_url"] = SOURCE_URL
    pool["published_date"] = PUBLISHED_DATE

    print(pool[["jersey_rank", "jersey_name", "is_batter", "recent_games", "active"]].to_string(index=False))
    active_pool = pool[pool["active"]]
    print(f"\n{len(active_pool)} of {len(JERSEY_TOP20)} jersey-top-20 names are active batters "
          f"in the last {LOOKBACK_DAYS} days.")
    print("Excluded:", pool[~pool["active"]]["jersey_name"].tolist())

    pool.to_csv("data/jersey_popularity_pool.csv", index=False)
    print("\nWrote data/jersey_popularity_pool.csv")


if __name__ == "__main__":
    main()

"""
Build the two 'tonight' dashboard sections by joining today's slate
(fetch_todays_slate.py output) against our trailing-form models, restricted
to games that haven't started yet (so these are genuinely forward-looking,
not recaps of games already over).

  1. top5_tonight       -- best trailing-PAA hitters in tonight's lineups
  2. worst5_pitchers_tonight -- highest PAA-allowed among tonight's probable starters

Guards against the small-sample rookie trap: a hitter batting .500 in just
30 plate appearances (their entire season so far) is a classic small-sample
fluke -- even a truly average hitter has a real chance of running that hot by
luck alone over so few tries. A trailing-10-game window can never exceed
~40-50 PA on its own, so raising that threshold alone can't fix this; instead
we additionally require a real SEASON-TOTAL PA floor, so someone whose entire
MLB track record so far *is* the trailing window gets excluded regardless of
how hot their rate looks.
"""
import pandas as pd

from backfit_model import build_trailing_stats

NOT_STARTED = {"Pre-Game", "Scheduled", "Warmup"}
MIN_TRAILING_PA = 30
MIN_SEASON_PA = 75
WINDOW = 10


def _build_lineup_pool():
    """Combine tonight's confirmed lineups with a predicted-lineup fallback
    for any team that hasn't posted an official lineup yet. Confirmed always
    wins when available; predicted (each team's most recent game) fills the
    gap and is clearly tagged so the dashboard can flag it as unofficial."""
    confirmed = pd.read_csv("data/todays_lineups.csv")
    confirmed = confirmed[confirmed["status"].isin(NOT_STARTED)].copy()
    confirmed["source"] = "confirmed"

    probables = pd.read_csv("data/todays_probable_pitchers.csv")
    probables = probables[probables["status"].isin(NOT_STARTED)]
    tonight_opponent = probables.drop_duplicates(subset="team").set_index("team")["opponent"]
    tonight_daynight = probables.drop_duplicates(subset="team").set_index("team")["day_night"]
    tonight_opp_pitcher = probables.drop_duplicates(subset="team").set_index("team")["pitcher_id"]

    teams_confirmed = set(confirmed["team"].unique())
    teams_tonight = set(probables["team"].unique())
    teams_needing_prediction = teams_tonight - teams_confirmed

    try:
        predicted = pd.read_csv("data/predicted_lineups.csv")
    except FileNotFoundError:
        predicted = pd.DataFrame(columns=confirmed.columns)

    predicted = predicted[predicted["team"].isin(teams_needing_prediction)].copy()
    if len(predicted):
        predicted["opponent"] = predicted["team"].map(tonight_opponent)
        predicted["day_night"] = predicted["team"].map(tonight_daynight)
        predicted["source"] = "predicted"
        predicted["status"] = "Predicted"

    combined_cols = ["game_pk", "game_date", "status", "team", "opponent", "batter_id", "batter_name", "source", "day_night"]
    pool = pd.concat([confirmed[combined_cols], predicted.reindex(columns=combined_cols)], ignore_index=True)
    # opposing starter's pitcher_id -- the team's opponent is who they're
    # facing, so look up that opponent's probable pitcher
    pool["opp_pitcher_id"] = pool["opponent"].map(tonight_opp_pitcher)
    return pool


def build_top5_hitters():
    lineups = _build_lineup_pool()

    raw = pd.read_csv("data/batting_game_logs_2026.csv", parse_dates=["game_date"])

    season_pa = raw.groupby("batter")["pa"].sum().rename("season_pa")

    trailing = build_trailing_stats(raw, WINDOW)
    latest = trailing.sort_values(["batter", "game_date"]).groupby("batter").tail(1)
    latest = latest[["batter", "trailing_paa", "trailing_pa", "game_date"]].rename(
        columns={"batter": "batter_id", "game_date": "stats_as_of"}
    )
    latest = latest.merge(season_pa.rename_axis("batter_id"), on="batter_id", how="left")

    joined = lineups.merge(latest, on="batter_id", how="inner")
    joined = joined[
        (joined["trailing_pa"] >= MIN_TRAILING_PA) & (joined["season_pa"] >= MIN_SEASON_PA)
    ]
    joined = joined.drop_duplicates(subset="batter_id")
    top5 = joined.sort_values("trailing_paa", ascending=False).head(5).reset_index(drop=True)
    top5["rank"] = top5.index + 1
    return top5[["rank", "batter_id", "batter_name", "team", "opponent", "trailing_paa", "trailing_pa",
                 "season_pa", "stats_as_of", "source", "day_night", "opp_pitcher_id"]]


def build_worst5_pitchers():
    probables = pd.read_csv("data/todays_probable_pitchers.csv")
    probables = probables[probables["status"].isin(NOT_STARTED)]

    season = pd.read_csv("data/pitcher_season_stats_2026.csv")
    season = season.rename(columns={"pitcher": "pitcher_id"})

    joined = probables.merge(
        season[["pitcher_id", "batters_faced", "hits_allowed", "paa_allowed", "baa"]],
        on="pitcher_id", how="inner",
    )
    joined = joined.drop_duplicates(subset="pitcher_id")
    worst5 = joined.sort_values("paa_allowed", ascending=False).head(5).reset_index(drop=True)
    worst5["rank"] = worst5.index + 1
    return worst5[["rank", "pitcher_id", "pitcher_name", "team", "opponent", "paa_allowed", "baa",
                   "batters_faced", "day_night"]]


def main():
    top5 = build_top5_hitters()
    print("=== Top 5 hit picks tonight ===")
    print(top5.to_string(index=False))
    top5.to_csv("data/top5_tonight.csv", index=False)

    print()
    worst5 = build_worst5_pitchers()
    print("=== Worst 5 starting pitchers tonight ===")
    print(worst5.to_string(index=False))
    worst5.to_csv("data/worst5_pitchers_tonight.csv", index=False)


if __name__ == "__main__":
    main()

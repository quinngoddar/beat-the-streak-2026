"""Build a 'who would the model pick tomorrow' leaderboard: each player's most
recent trailing-10-game PAA, for players with enough recent playing time."""
import pandas as pd

from backfit_model import build_trailing_stats, MIN_TRAILING_PA

CSV_PATH = "data/batting_game_logs_2026.csv"
WINDOW = 10


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
    df = build_trailing_stats(raw, WINDOW)

    latest = (
        df.sort_values(["batter", "game_date"])
        .groupby("batter")
        .tail(1)
        .query("trailing_pa >= @MIN_TRAILING_PA")
        .sort_values("trailing_paa", ascending=False)
        .head(15)
    )
    latest = latest[["player_name", "game_date", "trailing_paa", "trailing_pa"]].reset_index(drop=True)
    latest["rank"] = latest.index + 1

    print(latest.to_string(index=False))
    latest.to_csv("data/current_leaderboard_2026.csv", index=False)
    print("\nWrote data/current_leaderboard_2026.csv")


if __name__ == "__main__":
    main()

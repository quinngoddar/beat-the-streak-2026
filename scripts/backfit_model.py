"""
Backfit Beat-the-Streak simulation for the 2026 season, inspired by
ryan112358/beat-the-streak's backtesting-framework approach.

Pick rule (deliberately simple): each day, among players who played that day,
pick whoever has the best trailing plate-appearance-average (PAA) using ONLY
games strictly before that day (min 20 trailing PA to avoid small-sample
noise). Then check whether that pick actually got a hit (GWH) that day.

This is a genuine backtest in the sense that each day's pick only uses data
known before that day. It is still "backfitting" in spirit -- it has no real
forecasting signal (matchup, pitcher, park, weather), just past performance --
which is exactly the caveat the assignment asks us to surface: fitting history
is not the same as predicting the future.
"""
import pandas as pd

CSV_PATH = "data/batting_game_logs_2026.csv"
MIN_TRAILING_PA = 20
TRAILING_WINDOW = None  # None = full season-to-date; int = last N games only


def build_trailing_stats(df: pd.DataFrame, window: int | None) -> pd.DataFrame:
    df = df.sort_values(["batter", "game_date"]).copy()
    grp = df.groupby("batter")
    if window is None:
        df["trailing_hits"] = grp["hits"].cumsum() - df["hits"]
        df["trailing_pa"] = grp["pa"].cumsum() - df["pa"]
    else:
        # shift(1) excludes the current game, then roll over the prior `window` games
        shifted_hits = grp["hits"].shift(1)
        shifted_pa = grp["pa"].shift(1)
        df["trailing_hits"] = shifted_hits.groupby(df["batter"]).rolling(window, min_periods=1).sum().reset_index(level=0, drop=True)
        df["trailing_pa"] = shifted_pa.groupby(df["batter"]).rolling(window, min_periods=1).sum().reset_index(level=0, drop=True)
    df["trailing_paa"] = df["trailing_hits"] / df["trailing_pa"]
    return df


def pick_daily_players(df: pd.DataFrame) -> pd.DataFrame:
    eligible = df[df["trailing_pa"] >= MIN_TRAILING_PA].copy()
    idx = eligible.groupby("game_date")["trailing_paa"].idxmax()
    picks = eligible.loc[idx].sort_values("game_date").reset_index(drop=True)
    return picks[["game_date", "player_name", "trailing_paa", "trailing_pa", "gwh", "hits", "ab"]]


def simulate_streak(picks: pd.DataFrame) -> pd.DataFrame:
    streaks = []
    current = 0
    longest = 0
    for _, row in picks.iterrows():
        if row["gwh"] == 1:
            current += 1
        else:
            current = 0
        longest = max(longest, current)
        streaks.append(current)
    picks = picks.copy()
    picks["streak_after_pick"] = streaks
    picks.attrs["longest_streak"] = longest
    return picks


def find_top_streaks(picks: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """Identify contiguous runs of hits (the actual streaks, not just the
    running counter), with start/end dates and which players carried each
    one -- narrative context for the wall-of-checkmarks chart."""
    picks = picks.reset_index(drop=True)
    run_id = (picks["gwh"] == 0).cumsum()
    streaks = []
    for rid, group in picks[picks["gwh"] == 1].groupby(run_id):
        streaks.append({
            "start_date": group["game_date"].min(),
            "end_date": group["game_date"].max(),
            "length": len(group),
            "players": ", ".join(dict.fromkeys(group["player_name"])),
        })
    result = pd.DataFrame(streaks).sort_values("length", ascending=False).head(top_n).reset_index(drop=True)
    result["rank"] = result.index + 1
    return result[["rank", "start_date", "end_date", "length", "players"]]


def main():
    raw = pd.read_csv(CSV_PATH, parse_dates=["game_date"])

    print("Sweeping trailing-window sizes to see which produces the longest backfit streak:")
    results = {}
    for window in [10, 15, 20, 30, None]:
        df = build_trailing_stats(raw, window)
        picks = pick_daily_players(df)
        picks = simulate_streak(picks)
        label = "full season" if window is None else f"last {window} games"
        results[window] = picks
        print(f"  {label:>14}: longest streak = {picks.attrs['longest_streak']}")

    best_window = max(results, key=lambda w: results[w].attrs["longest_streak"])
    picks = results[best_window]
    longest = picks.attrs["longest_streak"]
    best_label = "full season" if best_window is None else f"last {best_window} games"
    print(f"\nBest window: {best_label} (longest streak = {longest})")
    print()
    print("Around the longest streak run:")
    end_idx = picks[picks["streak_after_pick"] == longest].index[0]
    start_idx = max(0, end_idx - longest - 2)
    print(picks.iloc[start_idx:end_idx + 1].to_string(index=False))

    picks.to_csv("data/backfit_daily_picks_2026.csv", index=False)
    print(f"\nWrote {len(picks)} rows to data/backfit_daily_picks_2026.csv (window={best_label})")

    top_streaks = find_top_streaks(picks)
    print("\nTop streaks:")
    print(top_streaks.to_string(index=False))
    top_streaks.to_csv("data/backfit_top_streaks.csv", index=False)
    print(f"\nWrote {len(top_streaks)} rows to data/backfit_top_streaks.csv")


if __name__ == "__main__":
    main()

"""
Track record scorecard for the 'Gone With The Wind' HR picks: for every
past date we've logged a wind-boosted power pick (log_wind_picks.py), check
whether that batter actually hit a home run that specific game. Mirrors
score_pick_history.py's pattern.

Home runs aren't in our season batting log (which only tracks any-hit via
gwh, not home-run specifically), so this recomputes per-game HR directly
from the same cached Statcast pull fetch_hr_rate_stats.py already uses for
season HR totals -- same source, just grouped by game instead of by
season, and reused here at no extra network cost (pybaseball caches it on
disk).

Also settles a simulated $BET_SIZE straight bet against the Kalshi price
logged at pick time (log_wind_picks.py / fetch_kalshi_hr_odds.py). A pick
with no Kalshi market that night is NOT a $0 result -- there was no bet to
place, so it's excluded from the running total entirely rather than
diluting it.
"""
from datetime import date, timedelta

import pandas as pd

from fetch_2026_batting_logs import fetch_statcast

WIND_HISTORY_PATH = "data/wind_pick_history.csv"
BET_SIZE = 10.0
OUT_COLS = [
    "pick_date", "rank", "best_hr_batter", "team", "opponent", "park_name", "result", "hit_hr",
    "kalshi_price", "bet_placed", "payout", "profit",
]


def per_game_hr(pitches: pd.DataFrame) -> pd.DataFrame:
    reg = pitches[pitches["game_type"] == "R"].copy()
    reg["game_date"] = pd.to_datetime(reg["game_date"])
    pa_rows = reg[reg["events"].notna()].copy()
    pa_rows["is_hr"] = (pa_rows["events"] == "home_run").astype(int)
    return pa_rows.groupby(["batter", "game_date"])["is_hr"].max().reset_index()


def main():
    try:
        history = pd.read_csv(WIND_HISTORY_PATH, parse_dates=["pick_date"])
    except FileNotFoundError:
        print("No wind pick history yet -- nothing to score.")
        pd.DataFrame(columns=OUT_COLS).to_csv("data/wind_pick_track_record.csv", index=False)
        return

    today = pd.Timestamp(date.today())
    resolvable = history[history["pick_date"] < today].copy()

    if len(resolvable) == 0:
        print("No resolvable wind picks yet (all logged picks are for today or later). Check back tomorrow.")
        pd.DataFrame(columns=OUT_COLS).to_csv("data/wind_pick_track_record.csv", index=False)
        return

    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)  # pybaseball caches this on disk -- no new network cost
    hr_lookup = per_game_hr(pitches).rename(columns={"batter": "batter_id", "game_date": "pick_date"})

    scored = resolvable.merge(hr_lookup, on=["batter_id", "pick_date"], how="left")
    scored["result"] = scored["is_hr"].map({1: "HR", 0: "No HR"}).fillna("Did not play")
    scored["hit_hr"] = scored["is_hr"]

    resolved = scored[scored["result"] != "Did not play"]
    rank1 = resolved[resolved["rank"] == 1]

    print(f"Resolved wind picks: {len(resolved)} across {resolved['pick_date'].nunique()} nights "
          f"({len(scored) - len(resolved)} were scratched/did-not-play and excluded)")
    if len(rank1):
        rank1_rate = rank1["hit_hr"].mean()
        print(f"#1 wind pick HR rate: {rank1['hit_hr'].sum():.0f} / {len(rank1)} nights ({rank1_rate:.1%})")
    if len(resolved):
        overall_rate = resolved["hit_hr"].mean()
        print(f"All wind picks combined HR rate: {resolved['hit_hr'].sum():.0f} / {len(resolved)} ({overall_rate:.1%})")

    # can_bet requires BOTH a logged Kalshi market at pick time AND an
    # actual resolved game (can't settle a bet on a scratched player).
    if "market_found" not in scored.columns:
        scored["market_found"] = False
        scored["kalshi_price"] = pd.NA
    can_bet = scored["market_found"].fillna(False) & (scored["result"] != "Did not play")
    scored["bet_placed"] = can_bet
    scored["payout"] = ((BET_SIZE / scored["kalshi_price"]) * scored["hit_hr"]).where(can_bet)
    scored["profit"] = (scored["payout"] - BET_SIZE).where(can_bet)

    bets = scored[scored["bet_placed"]]
    if len(bets):
        total_profit = bets["profit"].sum()
        print(f"\nSimulated ${BET_SIZE:.0f} straight bets: {len(bets)} placed "
              f"({len(resolved) - len(bets)} resolved picks had no Kalshi market -- excluded), "
              f"total profit: ${total_profit:+.2f}")

    scored[OUT_COLS].sort_values(["pick_date", "rank"]).to_csv("data/wind_pick_track_record.csv", index=False)
    print("\nWrote data/wind_pick_track_record.csv")


if __name__ == "__main__":
    main()

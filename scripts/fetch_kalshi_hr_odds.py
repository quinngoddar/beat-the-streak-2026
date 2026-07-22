"""
Pull live '1+ home runs tonight' odds from Kalshi's public prediction
market for each of tonight's 3 wind-boosted HR picks (Gone With The Wind).
Kalshi's market-read endpoints are public -- no API key or login needed.

Not every batter has a market: Kalshi only lists props for roughly the
7-8 most notable hitters per game, not every starter, so a real "no
market available" outcome is expected and handled explicitly (not treated
as an error, not silently skipped).
"""
import sys

import pandas as pd
import requests

KALSHI_MARKETS_URL = "https://api.elections.kalshi.com/trade-api/v2/markets"
SUFFIXES = {"Jr.", "Jr", "Sr.", "Sr", "II", "III", "IV"}


def fetch_open_hr_markets() -> list:
    resp = requests.get(KALSHI_MARKETS_URL, params={
        "series_ticker": "KXMLBHR", "status": "open", "limit": 1000,
    }, timeout=30)
    resp.raise_for_status()
    return resp.json()["markets"]


def find_market_for_player(markets: list, player_name: str):
    """Match on the '<Player>: 1+ home runs?' title Kalshi uses. Falls
    back to a last-name + first-initial match, since Kalshi and our own
    MLB Stats API name formatting can differ on accents (e.g. accented
    letters may or may not round-trip identically)."""
    target = f"{player_name}: 1+ home runs?"
    for m in markets:
        if m["title"] == target:
            return m

    name_parts = [p for p in player_name.split() if p not in SUFFIXES]
    if not name_parts:
        return None
    last_name = name_parts[-1]
    first_initial = player_name[0]
    candidates = [
        m for m in markets
        if m["title"].startswith(f"{last_name}:") or f" {last_name}:" in m["title"]
    ]
    candidates = [m for m in candidates if m["title"][0] == first_initial]
    return candidates[0] if len(candidates) == 1 else None


def main():
    winding_up = pd.read_csv("data/winding_up.csv")
    out_cols = ["rank", "best_hr_batter", "batter_id", "kalshi_ticker", "kalshi_price", "market_found"]

    if len(winding_up) == 0:
        print("No wind picks today -- nothing to fetch odds for.")
        pd.DataFrame(columns=out_cols).to_csv("data/wind_kalshi_odds.csv", index=False)
        return

    try:
        markets = fetch_open_hr_markets()
    except Exception as e:
        print(f"Could not reach Kalshi's API ({e}) -- writing 'no market' for all picks.", file=sys.stderr)
        markets = []

    rows = []
    for _, row in winding_up.iterrows():
        market = find_market_for_player(markets, row["best_hr_batter"]) if markets else None
        price = float(market["yes_ask_dollars"]) if market else None
        found = market is not None and price is not None and price > 0
        rows.append({
            "rank": row["rank"], "best_hr_batter": row["best_hr_batter"], "batter_id": row["batter_id"],
            "kalshi_ticker": market["ticker"] if found else None,
            "kalshi_price": price if found else None,
            "market_found": found,
        })

    result = pd.DataFrame(rows)[out_cols]
    result.to_csv("data/wind_kalshi_odds.csv", index=False)
    print(result.to_string(index=False))
    print(f"\nWrote {len(result)} rows to data/wind_kalshi_odds.csv "
          f"({int(result['market_found'].sum())} of {len(result)} had a live market)")


if __name__ == "__main__":
    main()

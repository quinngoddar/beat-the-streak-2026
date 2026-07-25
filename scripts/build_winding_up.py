"""
'Winding Up' section: combine tonight's wind conditions with power-hitting
stats. For the parks with the strongest wind blowing out tonight, find
whoever in that specific game's lineup (confirmed or predicted) has the
best home run rate this season, and generate a plain-language reason
combining their power numbers with the wind bonus.
"""
import sys

import pandas as pd

from build_tonight_sections import _build_lineup_pool, NOT_STARTED

TOP_N_PARKS = 3


def main():
    wind = pd.read_csv("data/wind_conditions_tonight.csv")
    blowing_out = wind[wind["classification"] == "Blowing out"].sort_values(
        "out_component_mph", ascending=False
    )

    if len(blowing_out) == 0:
        print("No parks blowing out tonight -- writing empty Winding Up.", file=sys.stderr)
        pd.DataFrame(columns=[
            "rank", "team", "opponent", "park_name", "wind_speed_mph", "wind_from",
            "out_component_mph", "best_hr_batter", "batter_id", "hr", "ab", "hr_rate", "why_text",
            "ba", "xba", "hard_hit_pct", "sweet_spot_pct",
        ]).to_csv("data/winding_up.csv", index=False)
        return

    probables = pd.read_csv("data/todays_probable_pitchers.csv")
    probables = probables[probables["status"].isin(NOT_STARTED)]
    # covers.com lists tonight's weather for every park regardless of whether
    # it's actually hosting a game, so each team's home park shows up in the
    # wind data whether they're home or on the road tonight. Restrict to
    # is_home rows so only the park actually hosting each game can match --
    # otherwise both teams' home parks resolve to the same real-life game
    # (e.g. Brewers @ Rockies producing both an American Family Field row
    # and a spurious Coors Field row for a game that isn't in Denver tonight).
    home_probables = probables[probables["is_home"]]
    team_opponent = home_probables.drop_duplicates(subset="team").set_index("team")["opponent"]

    lineup_pool = _build_lineup_pool()
    hr_rates = pd.read_csv("data/hr_rate_stats_2026.csv").rename(columns={"batter": "batter_id"})
    adv_metrics = pd.read_csv("data/advanced_batter_metrics_2026.csv").rename(columns={"batter": "batter_id"})

    rows = []
    for _, wind_row in blowing_out.iterrows():
        if len(rows) >= TOP_N_PARKS:
            break

        team = wind_row["team"]
        opponent = team_opponent.get(team)
        if opponent is None:
            continue

        game_batters = lineup_pool[lineup_pool["team"].isin([team, opponent])]
        joined = game_batters.merge(hr_rates, on="batter_id", how="inner").drop_duplicates(subset="batter_id")
        if len(joined) == 0:
            continue
        best = joined.sort_values("hr_rate", ascending=False).iloc[0]

        adv_row = adv_metrics[adv_metrics["batter_id"] == best["batter_id"]]
        adv_row = adv_row.iloc[0] if len(adv_row) > 0 else None

        why_text = (
            f"{best['batter_name']} has {int(best['hr'])} home runs this season "
            f"({best['hr_rate']:.1%} of at-bats) -- and tonight's {wind_row['wind_speed_mph']:.0f} mph "
            f"wind blowing out at {wind_row['park_name']} gives an extra boost."
        )
        rows.append({
            "team": team, "opponent": opponent, "park_name": wind_row["park_name"],
            "wind_speed_mph": wind_row["wind_speed_mph"], "wind_from": wind_row["wind_from"],
            "out_component_mph": wind_row["out_component_mph"],
            "best_hr_batter": best["batter_name"], "batter_id": int(best["batter_id"]),
            "hr": int(best["hr"]), "ab": int(best["ab"]),
            "hr_rate": best["hr_rate"], "why_text": why_text,
            "ba": adv_row["ba"] if adv_row is not None else None,
            "xba": adv_row["xba"] if adv_row is not None else None,
            "hard_hit_pct": adv_row["hard_hit_pct"] if adv_row is not None else None,
            "sweet_spot_pct": adv_row["sweet_spot_pct"] if adv_row is not None else None,
        })

    cols = ["rank", "team", "opponent", "park_name", "wind_speed_mph", "wind_from",
            "out_component_mph", "best_hr_batter", "batter_id", "hr", "ab", "hr_rate", "why_text",
            "ba", "xba", "hard_hit_pct", "sweet_spot_pct"]

    if len(rows) == 0:
        print("No blowing-out park had a joinable lineup+HR-rate match tonight "
              "(likely lineups/probables not posted yet) -- writing empty Winding Up.", file=sys.stderr)
        pd.DataFrame(columns=cols).to_csv("data/winding_up.csv", index=False)
        return

    result = pd.DataFrame(rows).reset_index(drop=True)
    result["rank"] = result.index + 1
    result = result[cols]

    print(result.to_string(index=False))
    result.to_csv("data/winding_up.csv", index=False)
    print(f"\nWrote {len(result)} rows to data/winding_up.csv")


if __name__ == "__main__":
    main()

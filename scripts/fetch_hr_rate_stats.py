"""
Season-to-date home run rate per batter -- the power-hitting half of the
'Winding Up' section, paired with tonight's wind conditions. Reuses the
same Statcast pull as fetch_2026_batting_logs.py (pybaseball's on-disk cache
makes re-pulling the same date range fast, not a fresh download); the only
difference is tracking home runs specifically instead of lumping all hit
types into one bucket.
"""
import sys

import pandas as pd

from fetch_2026_batting_logs import fetch_statcast
from datetime import date, timedelta

MIN_SEASON_AB = 75


def aggregate_hr_rate(pitches: pd.DataFrame) -> pd.DataFrame:
    reg = pitches[pitches["game_type"] == "R"].copy()
    pa_rows = reg[reg["events"].notna()].copy()

    pa_rows["is_hr"] = (pa_rows["events"] == "home_run").astype(int)
    non_ab_events = {
        "walk", "hit_by_pitch", "sac_fly", "sac_fly_double_play",
        "sac_bunt", "sac_bunt_double_play", "catcher_interf",
    }
    pa_rows["is_ab"] = (~pa_rows["events"].isin(non_ab_events)).astype(int)

    season = (
        pa_rows.groupby("batter")
        .agg(hr=("is_hr", "sum"), ab=("is_ab", "sum"), pa=("events", "count"))
        .reset_index()
    )
    season["hr_rate"] = season["hr"] / season["ab"]
    return season[season["ab"] >= MIN_SEASON_AB].sort_values("hr_rate", ascending=False)


def attach_names(df: pd.DataFrame) -> pd.DataFrame:
    import pybaseball
    ids = df["batter"].unique().tolist()
    print(f"Looking up names for {len(ids)} batters ...", file=sys.stderr)
    lookup = pybaseball.playerid_reverse_lookup(ids, key_type="mlbam")
    lookup["player_name"] = lookup["name_first"].str.title() + " " + lookup["name_last"].str.title()
    name_map = lookup.set_index("key_mlbam")["player_name"]
    df["player_name"] = df["batter"].map(name_map)
    return df


def main():
    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)
    hr_rates = aggregate_hr_rate(pitches)
    hr_rates = attach_names(hr_rates)

    print(f"Power hitters (min {MIN_SEASON_AB} AB): {len(hr_rates)}")
    print(hr_rates.head(10)[["player_name", "hr", "ab", "hr_rate"]].to_string(index=False))

    hr_rates.to_csv("data/hr_rate_stats_2026.csv", index=False)
    print(f"\nWrote {len(hr_rates)} rows to data/hr_rate_stats_2026.csv")


if __name__ == "__main__":
    main()

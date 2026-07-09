"""
Season-to-date pitcher aggregate: hits allowed per plate appearance faced
(PAA-allowed) -- the pitcher-side mirror of our hitter PAA metric, so the
whole dashboard stays on one consistent, explainable stat.

Reuses the same Statcast pull as fetch_2026_batting_logs.py; pybaseball's
on-disk cache means re-pulling the same date range is fast, not a fresh
full download.
"""
import sys

import pandas as pd
import pybaseball

from fetch_2026_batting_logs import SEASON_START, HIT_EVENTS, NON_AB_EVENTS, fetch_statcast
from datetime import date, timedelta


def aggregate_pitcher_season(pitches: pd.DataFrame) -> pd.DataFrame:
    reg = pitches[pitches["game_type"] == "R"].copy()
    pa_rows = reg[reg["events"].notna()].copy()

    pa_rows["is_hit"] = pa_rows["events"].isin(HIT_EVENTS).astype(int)
    pa_rows["is_ab"] = (~pa_rows["events"].isin(NON_AB_EVENTS)).astype(int)

    season = (
        pa_rows.groupby("pitcher")
        .agg(
            batters_faced=("events", "count"),
            hits_allowed=("is_hit", "sum"),
            ab_faced=("is_ab", "sum"),
        )
        .reset_index()
    )
    season["paa_allowed"] = season["hits_allowed"] / season["batters_faced"]
    season["baa"] = season["hits_allowed"] / season["ab_faced"]
    return season


def attach_names(df: pd.DataFrame) -> pd.DataFrame:
    ids = df["pitcher"].unique().tolist()
    print(f"Looking up names for {len(ids)} pitchers ...", file=sys.stderr)
    lookup = pybaseball.playerid_reverse_lookup(ids, key_type="mlbam")
    lookup["pitcher_name"] = lookup["name_first"].str.title() + " " + lookup["name_last"].str.title()
    name_map = lookup.set_index("key_mlbam")["pitcher_name"]
    df["pitcher_name"] = df["pitcher"].map(name_map)
    return df


def main():
    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)
    season = aggregate_pitcher_season(pitches)
    season = attach_names(season)
    season = season[season["batters_faced"] >= 30].sort_values("paa_allowed", ascending=False)

    out_path = "data/pitcher_season_stats_2026.csv"
    season.to_csv(out_path, index=False)
    print(f"Wrote {len(season):,} pitcher rows to {out_path}", file=sys.stderr)
    print(season.head(10).to_string(index=False))


if __name__ == "__main__":
    main()

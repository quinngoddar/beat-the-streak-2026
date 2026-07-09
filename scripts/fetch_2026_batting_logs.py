"""
Pull 2026 regular-season Statcast (pitch-by-pitch) data and aggregate it into a
per-player-per-game batting log: one row per (player, game) with hits, at-bats,
and plate appearances for that game.

pybaseball doesn't expose a ready-made per-player-per-game hit log, so we build
one ourselves from Statcast, the same underlying data source ryan112358/beat-the-streak
uses via pybaseball.
"""
import sys
from datetime import date, timedelta

import pandas as pd
import pybaseball

SEASON_START = "2026-03-25"

HIT_EVENTS = {"single", "double", "triple", "home_run"}
NON_AB_EVENTS = {
    "walk", "hit_by_pitch", "sac_fly", "sac_fly_double_play",
    "sac_bunt", "sac_bunt_double_play", "catcher_interf",
}


def fetch_statcast(end_dt: str) -> pd.DataFrame:
    pybaseball.cache.enable()
    print(f"Fetching Statcast data {SEASON_START} to {end_dt} ...", file=sys.stderr)
    df = pybaseball.statcast(start_dt=SEASON_START, end_dt=end_dt)
    print(f"Raw pitch-level rows: {len(df):,}", file=sys.stderr)
    return df


def aggregate_to_game_logs(pitches: pd.DataFrame) -> pd.DataFrame:
    reg = pitches[pitches["game_type"] == "R"].copy()

    pa_rows = reg[reg["events"].notna()].copy()

    pa_rows["is_hit"] = pa_rows["events"].isin(HIT_EVENTS).astype(int)
    pa_rows["is_ab"] = (~pa_rows["events"].isin(NON_AB_EVENTS)).astype(int)

    logs = (
        pa_rows.groupby(["game_pk", "game_date", "batter"])
        .agg(
            pa=("events", "count"),
            hits=("is_hit", "sum"),
            ab=("is_ab", "sum"),
            home_team=("home_team", "first"),
            away_team=("away_team", "first"),
        )
        .reset_index()
    )
    logs["gwh"] = (logs["hits"] > 0).astype(int)
    return logs


def attach_names(logs: pd.DataFrame) -> pd.DataFrame:
    batter_ids = logs["batter"].unique().tolist()
    print(f"Looking up names for {len(batter_ids)} players ...", file=sys.stderr)
    lookup = pybaseball.playerid_reverse_lookup(batter_ids, key_type="mlbam")
    lookup["player_name"] = lookup["name_first"].str.title() + " " + lookup["name_last"].str.title()
    name_map = lookup.set_index("key_mlbam")["player_name"]
    logs["player_name"] = logs["batter"].map(name_map)
    return logs


def main():
    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)
    logs = aggregate_to_game_logs(pitches)
    logs = attach_names(logs)
    logs = logs.sort_values(["game_date", "player_name"]).reset_index(drop=True)

    out_path = "data/batting_game_logs_2026.csv"
    logs.to_csv(out_path, index=False)
    print(f"Wrote {len(logs):,} player-game rows to {out_path}", file=sys.stderr)
    print(logs.head(10).to_string())


if __name__ == "__main__":
    main()

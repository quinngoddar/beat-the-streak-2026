"""
Baseball Savant-style splits: day/night, platoon (vs LHP/RHP), and pitch-type
performance per batter, plus each pitcher's throwing hand and pitch mix --
the ingredients for matchup-aware reasoning instead of a single blended PAA
number. Reuses the same season-long Statcast pull as everything else
(pybaseball's on-disk cache means this is not a fresh download).
"""
import sys

import pandas as pd

from fetch_2026_batting_logs import fetch_statcast, HIT_EVENTS

MIN_SPLIT_PA = 20  # per-split minimum before we trust a rate


def load_daynight() -> pd.DataFrame:
    return pd.read_csv("data/game_daynight_2026.csv")


def compute_batter_splits(pitches: pd.DataFrame, daynight: pd.DataFrame) -> pd.DataFrame:
    reg = pitches[pitches["game_type"] == "R"].copy()
    pa_rows = reg[reg["events"].notna()].copy()
    pa_rows["is_hit"] = pa_rows["events"].isin(HIT_EVENTS).astype(int)
    pa_rows = pa_rows.merge(daynight, on="game_pk", how="left")

    def rate_by(df, group_col):
        g = df.groupby(["batter", group_col]).agg(hits=("is_hit", "sum"), pa=("is_hit", "count")).reset_index()
        g["paa"] = g["hits"] / g["pa"]
        return g

    day_night_split = rate_by(pa_rows, "day_night")
    day_night_wide = day_night_split.pivot(index="batter", columns="day_night", values=["paa", "pa"])
    day_night_wide.columns = [f"{stat}_{val}" for stat, val in day_night_wide.columns]
    day_night_wide = day_night_wide.reset_index()

    platoon_split = rate_by(pa_rows, "p_throws")
    platoon_wide = platoon_split.pivot(index="batter", columns="p_throws", values=["paa", "pa"])
    platoon_wide.columns = [
        f"{stat}_vs_{'LHP' if hand == 'L' else 'RHP'}" for stat, hand in platoon_wide.columns
    ]
    platoon_wide = platoon_wide.reset_index()

    pitch_type_split = rate_by(pa_rows, "pitch_type")
    pitch_type_split = pitch_type_split[pitch_type_split["pa"] >= MIN_SPLIT_PA]
    best_pitch = (
        pitch_type_split.sort_values("paa", ascending=False)
        .groupby("batter")
        .first()
        .reset_index()
        .rename(columns={"pitch_type": "best_pitch_type", "paa": "best_pitch_paa", "pa": "best_pitch_pa"})
        [["batter", "best_pitch_type", "best_pitch_paa", "best_pitch_pa"]]
    )

    # Season-long overall baseline PAA per batter -- the correct thing to
    # compare each split against. Comparing a split to a *trailing hot-streak*
    # number instead would make almost every split look like a letdown, since
    # a short hot window is naturally higher than a longer, more regressed
    # average -- that's a mismatched comparison, not a real signal.
    season_baseline = (
        pa_rows.groupby("batter").agg(hits=("is_hit", "sum"), pa=("is_hit", "count")).reset_index()
    )
    season_baseline["season_paa"] = season_baseline["hits"] / season_baseline["pa"]
    season_baseline = season_baseline[["batter", "season_paa"]]

    splits = day_night_wide.merge(platoon_wide, on="batter", how="outer").merge(best_pitch, on="batter", how="left")
    splits = splits.merge(season_baseline, on="batter", how="left")
    return splits


def compute_pitcher_profiles(pitches: pd.DataFrame) -> pd.DataFrame:
    reg = pitches[pitches["game_type"] == "R"].copy()
    throws = reg.groupby("pitcher")["p_throws"].agg(lambda s: s.mode().iat[0]).rename("throws")

    pitch_counts = reg.groupby(["pitcher", "pitch_type"]).size().reset_index(name="n")
    totals = pitch_counts.groupby("pitcher")["n"].transform("sum")
    pitch_counts["pct"] = pitch_counts["n"] / totals
    primary = pitch_counts.sort_values("pct", ascending=False).groupby("pitcher").first().reset_index()
    primary = primary.rename(columns={"pitch_type": "primary_pitch_type", "pct": "primary_pitch_pct"})[
        ["pitcher", "primary_pitch_type", "primary_pitch_pct"]
    ]

    profiles = primary.merge(throws, on="pitcher", how="left")
    return profiles


def attach_names(df: pd.DataFrame, id_col: str) -> pd.DataFrame:
    import pybaseball
    ids = df[id_col].dropna().unique().tolist()
    print(f"Looking up names for {len(ids)} players ({id_col})...", file=sys.stderr)
    lookup = pybaseball.playerid_reverse_lookup(ids, key_type="mlbam")
    lookup["player_name"] = lookup["name_first"].str.title() + " " + lookup["name_last"].str.title()
    name_map = lookup.set_index("key_mlbam")["player_name"]
    df["player_name"] = df[id_col].map(name_map)
    return df


def main():
    from datetime import date, timedelta
    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)
    daynight = load_daynight()

    batter_splits = compute_batter_splits(pitches, daynight)
    batter_splits = attach_names(batter_splits, "batter")
    batter_splits.to_csv("data/batter_savant_splits_2026.csv", index=False)
    print(f"Wrote {len(batter_splits)} rows to data/batter_savant_splits_2026.csv")
    print(batter_splits.head(5).to_string(index=False))

    pitcher_profiles = compute_pitcher_profiles(pitches)
    pitcher_profiles = attach_names(pitcher_profiles, "pitcher")
    pitcher_profiles.to_csv("data/pitcher_profiles_2026.csv", index=False)
    print(f"\nWrote {len(pitcher_profiles)} rows to data/pitcher_profiles_2026.csv")
    print(pitcher_profiles.head(5).to_string(index=False))


if __name__ == "__main__":
    main()

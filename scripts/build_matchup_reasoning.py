"""
Combine tonight's specific matchup context (day/night, opposing pitcher's
throwing hand and primary pitch) with each batter's Baseball Savant-style
splits to generate a real matchup note -- not just "he's been hot", but
"he's been hot AND tonight's specific matchup plays to his strengths (or
doesn't)". Adds a `matchup_note` column to top5_tonight.csv and enriches
worst5_pitchers_tonight.csv with the pitcher's own profile.

Only speaks up when a split has enough sample size (MIN_SPLIT_PA) to trust;
otherwise stays silent on that angle rather than citing a noisy small-sample
split as if it were meaningful.
"""
import pandas as pd

MIN_SPLIT_PA = 20
MEANINGFUL_DIFF = 0.025  # smaller than this and we call it "in line", not a real effect

PITCH_TYPE_NAMES = {
    "FF": "four-seam fastball", "SI": "sinker", "FC": "cutter",
    "SL": "slider", "CU": "curveball", "CH": "changeup",
    "FS": "splitter", "KC": "knuckle curve", "ST": "sweeper", "SV": "slurve",
}


def _compare_to_season(split_paa: float, season_paa: float) -> str:
    """Compare a split rate to the player's own season-long baseline (NOT to
    his trailing hot-streak number -- that would make almost every split look
    like a letdown, since a short hot window is naturally higher than a
    longer, more regressed average). Explicitly says whether this is a boost,
    a dip, or a wash, rather than leaving the reader to do the math."""
    diff = split_paa - season_paa
    if diff >= MEANINGFUL_DIFF:
        return f"a real boost over his {season_paa:.3f} season average"
    elif diff <= -MEANINGFUL_DIFF:
        return f"below his {season_paa:.3f} season average -- a caution flag on an otherwise hot pick"
    else:
        return f"right in line with his {season_paa:.3f} season average"


def build_top5_notes():
    top5 = pd.read_csv("data/top5_tonight.csv")
    # This script overwrites top5_tonight.csv in place, so re-running it
    # (e.g. via a second daily_refresh.py pass) would otherwise read its own
    # already-enriched output and append a second matchup_note column -- drop
    # any prior run's column first so this stays safely re-runnable.
    top5 = top5.drop(columns=["matchup_note"], errors="ignore")
    splits = pd.read_csv("data/batter_savant_splits_2026.csv").rename(columns={"batter": "batter_id"})
    pitchers = pd.read_csv("data/pitcher_profiles_2026.csv").rename(columns={"pitcher": "opp_pitcher_id"})

    merged = top5.merge(splits, on="batter_id", how="left", suffixes=("", "_split"))
    merged = merged.merge(pitchers, on="opp_pitcher_id", how="left", suffixes=("", "_pitcher"))

    notes = []
    for _, row in merged.iterrows():
        parts = []

        season_paa = row.get("season_paa")
        has_baseline = pd.notna(season_paa)

        dn = row.get("day_night")
        if dn in ("day", "night"):
            paa_col, pa_col = f"paa_{dn}", f"pa_{dn}"
            if pd.notna(row.get(pa_col)) and row[pa_col] >= MIN_SPLIT_PA:
                if has_baseline:
                    parts.append(f"in {dn} games (tonight's a {dn} game), hits {row[paa_col]:.3f} PAA -- "
                                 f"{_compare_to_season(row[paa_col], season_paa)}")
                else:
                    parts.append(f"hits {row[paa_col]:.3f} PAA in {dn} games (tonight's a {dn} game)")

        throws = row.get("throws")
        if throws in ("L", "R"):
            hand_label = "LHP" if throws == "L" else "RHP"
            paa_col, pa_col = f"paa_vs_{hand_label}", f"pa_vs_{hand_label}"
            if pd.notna(row.get(pa_col)) and row[pa_col] >= MIN_SPLIT_PA:
                if has_baseline:
                    parts.append(f"vs {hand_label} (tonight's starter throws {hand_label[:-1]}), hits "
                                 f"{row[paa_col]:.3f} PAA -- {_compare_to_season(row[paa_col], season_paa)}")
                else:
                    parts.append(f"hits {row[paa_col]:.3f} PAA vs {hand_label} (tonight's starter throws {hand_label[:-1]})")

        best_pitch = row.get("best_pitch_type")
        primary_pitch = row.get("primary_pitch_type")
        if (
            pd.notna(best_pitch) and pd.notna(primary_pitch) and best_pitch == primary_pitch
            and pd.notna(row.get("best_pitch_pa")) and row["best_pitch_pa"] >= MIN_SPLIT_PA
        ):
            pitch_label = PITCH_TYPE_NAMES.get(best_pitch, best_pitch)
            pct = row.get("primary_pitch_pct")
            pct_str = f", which tonight's starter throws {pct:.0%} of the time" if pd.notna(pct) else ""
            parts.append(f"his best pitch is the {pitch_label} ({row['best_pitch_paa']:.3f} PAA){pct_str}")

        notes.append(" -- and ".join(parts) if parts else "no additional matchup split meets our sample-size bar yet")

    merged["matchup_note"] = notes
    out_cols = list(top5.columns) + ["matchup_note"]
    merged[out_cols].to_csv("data/top5_tonight.csv", index=False)
    print(merged[["batter_name", "matchup_note"]].to_string(index=False))


def build_worst5_notes():
    worst5 = pd.read_csv("data/worst5_pitchers_tonight.csv")
    worst5 = worst5.drop(columns=["pitcher_profile_note"], errors="ignore")
    pitchers = pd.read_csv("data/pitcher_profiles_2026.csv").rename(columns={"pitcher": "pitcher_id"})

    merged = worst5.merge(pitchers, on="pitcher_id", how="left")

    def profile_note(row):
        if pd.isna(row.get("throws")):
            return "no pitch-mix data available yet"
        hand = "left-handed" if row["throws"] == "L" else "right-handed"
        pitch_label = PITCH_TYPE_NAMES.get(row.get("primary_pitch_type"), row.get("primary_pitch_type"))
        pct = row.get("primary_pitch_pct")
        pct_str = f" {pct:.0%} of the time" if pd.notna(pct) else ""
        return f"{hand}, leans on his {pitch_label}{pct_str}"

    merged["pitcher_profile_note"] = merged.apply(profile_note, axis=1)
    out_cols = list(worst5.columns) + ["pitcher_profile_note"]
    merged[out_cols].to_csv("data/worst5_pitchers_tonight.csv", index=False)
    print(merged[["pitcher_name", "pitcher_profile_note"]].to_string(index=False))


def main():
    print("=== Top 5 matchup notes ===")
    build_top5_notes()
    print("\n=== Worst 5 pitcher profiles ===")
    build_worst5_notes()


if __name__ == "__main__":
    main()

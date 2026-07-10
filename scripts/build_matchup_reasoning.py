"""
Generate the plain-language "why this pick" text for tonight's top 5 hitters
and worst 5 pitchers. All the underlying numbers (trailing form, matchup
splits, quality-of-contact metrics) are already merged and scored in
build_tonight_sections.py's composite-score step -- this script just turns
those columns into readable prose, it doesn't compute anything new.

Only speaks up when a split/metric has enough sample size to trust (or, for
league-average comparisons, only calls out a difference big enough to be
worth mentioning); otherwise stays quiet on that angle rather than treating
noise as signal.
"""
import pandas as pd

MIN_SPLIT_PA = 20
MEANINGFUL_DIFF = 0.025
MEANINGFUL_RATE_DIFF = 0.03  # for K%, wider natural spread than PAA-type rates

PITCH_TYPE_NAMES = {
    "FF": "four-seam fastball", "SI": "sinker", "FC": "cutter",
    "SL": "slider", "CU": "curveball", "CH": "changeup",
    "FS": "splitter", "KC": "knuckle curve", "ST": "sweeper", "SV": "slurve",
}


def _compare_to_season(split_paa: float, season_paa: float) -> str:
    """Compare a split rate to the player's own season-long baseline (NOT to
    his trailing hot-streak number -- that would make almost every split look
    like a letdown, since a short hot window is naturally higher than a
    longer, more regressed average)."""
    diff = split_paa - season_paa
    if diff >= MEANINGFUL_DIFF:
        return f"a real boost over his {season_paa:.3f} season average"
    elif diff <= -MEANINGFUL_DIFF:
        return f"below his {season_paa:.3f} season average -- a caution flag on an otherwise hot pick"
    else:
        return f"right in line with his {season_paa:.3f} season average"


def _quality_case(row, league_avg) -> list:
    """The 'does the underlying skill back up the hot streak' factors:
    strikeout rate and BACON/xBACON, per Quinn's framing -- a high trailing
    PAA makes a much stronger case when it's paired with a low strikeout
    rate and strong contact quality, rather than being a lucky-bounces
    mirage. Each factor only speaks up if it's meaningfully different from
    league average in either direction."""
    parts = []

    k_pct = row.get("k_pct")
    if pd.notna(k_pct):
        k_diff = league_avg["k_pct"] - k_pct  # positive = strikes out less than average = good
        if k_diff >= MEANINGFUL_RATE_DIFF:
            parts.append(f"rarely strikes out ({k_pct:.1%} K rate vs a {league_avg['k_pct']:.1%} league average)")
        elif k_diff <= -MEANINGFUL_RATE_DIFF:
            parts.append(f"strikes out more than average ({k_pct:.1%} K rate vs a {league_avg['k_pct']:.1%} league average)")

    bacon, xbacon = row.get("bacon"), row.get("xbacon")
    if pd.notna(bacon) and pd.notna(xbacon):
        if bacon >= league_avg["bacon"] + MEANINGFUL_DIFF and xbacon >= league_avg["xbacon"] + MEANINGFUL_DIFF:
            parts.append(
                f"hits well when he puts the ball in play ({bacon:.3f} BACON / {xbacon:.3f} xBACON, "
                f"both above the {league_avg['bacon']:.3f} / {league_avg['xbacon']:.3f} league average)"
            )
        elif bacon <= league_avg["bacon"] - MEANINGFUL_DIFF and xbacon <= league_avg["xbacon"] - MEANINGFUL_DIFF:
            parts.append(
                f"has been below-average on contact this season ({bacon:.3f} BACON / {xbacon:.3f} xBACON "
                f"vs a {league_avg['bacon']:.3f} / {league_avg['xbacon']:.3f} league average)"
            )

    xba = row.get("xba")
    if pd.notna(xba):
        if xba >= league_avg["xba"] + MEANINGFUL_DIFF:
            parts.append(f"his {xba:.3f} expected batting average backs up real contact quality, not just lucky bounces")
        elif xba <= league_avg["xba"] - MEANINGFUL_DIFF:
            parts.append(f"his {xba:.3f} expected batting average is below league average -- some of this hot streak may be luck")

    hard_hit = row.get("hard_hit_pct")
    if pd.notna(hard_hit) and hard_hit >= league_avg["hard_hit_pct"] + 0.05:
        parts.append(f"hits the ball hard often ({hard_hit:.1%} hard-hit rate vs a {league_avg['hard_hit_pct']:.1%} league average)")

    return parts


def build_top5_notes():
    top5 = pd.read_csv("data/top5_tonight.csv")
    league_avg = pd.read_csv("data/league_avg_batter_metrics_2026.csv").set_index("metric")["league_avg"]

    notes = []
    for _, row in top5.iterrows():
        parts = []

        dn = row.get("day_night")
        if dn in ("day", "night") and pd.notna(row.get("season_paa")):
            paa_col, pa_col = f"paa_{dn}", f"pa_{dn}"
            if pd.notna(row.get(pa_col)) and row[pa_col] >= MIN_SPLIT_PA:
                parts.append(f"in {dn} games (tonight's a {dn} game), hits {row[paa_col]:.3f} PAA -- "
                             f"{_compare_to_season(row[paa_col], row['season_paa'])}")

        throws = row.get("throws")
        if throws in ("L", "R") and pd.notna(row.get("season_paa")):
            hand_label = "LHP" if throws == "L" else "RHP"
            paa_col, pa_col = f"paa_vs_{hand_label}", f"pa_vs_{hand_label}"
            if pd.notna(row.get(pa_col)) and row[pa_col] >= MIN_SPLIT_PA:
                parts.append(f"vs {hand_label} (tonight's starter throws {hand_label[:-1]}), hits "
                             f"{row[paa_col]:.3f} PAA -- {_compare_to_season(row[paa_col], row['season_paa'])}")

        best_pitch, primary_pitch = row.get("best_pitch_type"), row.get("primary_pitch_type")
        if (
            pd.notna(best_pitch) and pd.notna(primary_pitch) and best_pitch == primary_pitch
            and pd.notna(row.get("best_pitch_pa")) and row["best_pitch_pa"] >= MIN_SPLIT_PA
        ):
            pitch_label = PITCH_TYPE_NAMES.get(best_pitch, best_pitch)
            pct = row.get("primary_pitch_pct")
            pct_str = f", which tonight's starter throws {pct:.0%} of the time" if pd.notna(pct) else ""
            parts.append(f"his best pitch is the {pitch_label} ({row['best_pitch_paa']:.3f} PAA){pct_str}")

        matchup_text = " -- and ".join(parts) if parts else "no additional matchup split meets our sample-size bar yet"

        quality_parts = _quality_case(row, league_avg)
        quality_text = "; ".join(quality_parts) if quality_parts else "no underlying quality metric meaningfully differs from league average"

        notes.append(f"Matchup: {matchup_text}. Underlying skill: {quality_text}.")

    top5["matchup_note"] = notes
    top5.to_csv("data/top5_tonight.csv", index=False)
    print(top5[["batter_name", "composite_score", "trailing_paa"]].to_string(index=False))
    for _, row in top5.iterrows():
        print(f"\n{row['batter_name']}: {row['matchup_note']}")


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
    print("=== Top 5 matchup + quality notes ===")
    build_top5_notes()
    print("\n=== Worst 5 pitcher profiles ===")
    build_worst5_notes()


if __name__ == "__main__":
    main()

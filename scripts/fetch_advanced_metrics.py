"""
Advanced Baseball Savant-style quality-of-contact metrics per batter, season
to date. These feed the composite pick score alongside trailing form and
matchup splits -- the idea (Quinn's framing): a high trailing PAA makes a
much stronger case for a hit tonight when it's backed by real underlying
skill (low strikeout rate, strong contact quality) rather than being a
lucky-bounces mirage.

  - xBA: Statcast's own expected batting average from contact quality
    (estimated_ba_using_speedangle), already in our existing pitch-level
    pull -- no new data source needed.
  - BACON / xBACON: batting average / expected batting average on contact
    ONLY (denominator excludes strikeouts entirely, unlike normal AB) --
    isolates "when he does make contact, is it a hit" from his strikeout
    tendency, which K% already covers separately.
  - K% / contact rate: strikeouts per PA. Lower K% = more balls in play =
    more chances at a hit each game, independent of raw power/average.
  - Hard Hit % / sweet-spot %: quality-of-contact metrics that correlate
    with batting average on balls in play.

Also computes league-wide averages for each metric (among qualified
batters) so downstream scoring can judge each player relative to league
average, not just in isolation.
"""
import sys
from datetime import date, timedelta

import pandas as pd

from fetch_2026_batting_logs import fetch_statcast, HIT_EVENTS, NON_AB_EVENTS

MIN_SEASON_AB = 75
HARD_HIT_THRESHOLD_MPH = 95
SWEET_SPOT_MIN_DEG, SWEET_SPOT_MAX_DEG = 8, 32


def compute_advanced_metrics(pitches: pd.DataFrame) -> pd.DataFrame:
    reg = pitches[pitches["game_type"] == "R"].copy()
    pa_rows = reg[reg["events"].notna()].copy()

    pa_rows["is_hit"] = pa_rows["events"].isin(HIT_EVENTS).astype(int)
    pa_rows["is_ab"] = (~pa_rows["events"].isin(NON_AB_EVENTS)).astype(int)
    pa_rows["is_k"] = (pa_rows["events"] == "strikeout").astype(int)
    pa_rows["is_contact"] = pa_rows["estimated_ba_using_speedangle"].notna().astype(int)
    pa_rows["xba_for_ab"] = pa_rows["estimated_ba_using_speedangle"].where(pa_rows["is_ab"] == 1, other=pd.NA)
    # for AB-eligible PAs with no batted ball (i.e. strikeouts), expected hit
    # probability is 0, not missing -- fill those in so the xBA average is
    # over the full AB denominator, same as regular batting average is.
    pa_rows["xba_for_ab"] = pa_rows["xba_for_ab"].fillna(0).where(pa_rows["is_ab"] == 1)

    ab_rows = pa_rows[pa_rows["is_ab"] == 1]
    season = ab_rows.groupby("batter").agg(
        hits=("is_hit", "sum"), ab=("is_ab", "count"), pa=("is_ab", "size"),
        strikeouts=("is_k", "sum"), xba_sum=("xba_for_ab", "sum"),
    ).reset_index()
    # PA denominator for K% should include the full plate appearance count
    # (walks etc too), not just AB -- recompute from all pa_rows.
    full_pa = pa_rows.groupby("batter").size().rename("full_pa")
    season = season.merge(full_pa, on="batter", how="left")

    season["ba"] = season["hits"] / season["ab"]
    season["xba"] = season["xba_sum"] / season["ab"]
    season["k_pct"] = season["strikeouts"] / season["full_pa"]
    season["contact_rate"] = 1 - season["k_pct"]

    contact_rows = ab_rows[ab_rows["is_contact"] == 1]
    bacon = contact_rows.groupby("batter").agg(
        contact_hits=("is_hit", "sum"), contact_pa=("is_hit", "count"),
        xbacon_sum=("estimated_ba_using_speedangle", "sum"),
        hard_hit=("launch_speed", lambda s: (s >= HARD_HIT_THRESHOLD_MPH).sum()),
        sweet_spot=("launch_angle", lambda s: s.between(SWEET_SPOT_MIN_DEG, SWEET_SPOT_MAX_DEG).sum()),
    ).reset_index()
    bacon["bacon"] = bacon["contact_hits"] / bacon["contact_pa"]
    bacon["xbacon"] = bacon["xbacon_sum"] / bacon["contact_pa"]
    bacon["hard_hit_pct"] = bacon["hard_hit"] / bacon["contact_pa"]
    bacon["sweet_spot_pct"] = bacon["sweet_spot"] / bacon["contact_pa"]

    result = season.merge(
        bacon[["batter", "bacon", "xbacon", "hard_hit_pct", "sweet_spot_pct"]], on="batter", how="left"
    )
    result = result[result["ab"] >= MIN_SEASON_AB]
    return result[["batter", "ab", "ba", "xba", "k_pct", "contact_rate", "bacon", "xbacon",
                    "hard_hit_pct", "sweet_spot_pct"]]


def attach_names(df: pd.DataFrame) -> pd.DataFrame:
    import pybaseball
    ids = df["batter"].unique().tolist()
    print(f"Looking up names for {len(ids)} batters...", file=sys.stderr)
    lookup = pybaseball.playerid_reverse_lookup(ids, key_type="mlbam")
    lookup["player_name"] = lookup["name_first"].str.title() + " " + lookup["name_last"].str.title()
    name_map = lookup.set_index("key_mlbam")["player_name"]
    df["player_name"] = df["batter"].map(name_map)
    return df


def main():
    end_dt = (date.today() - timedelta(days=1)).isoformat()
    pitches = fetch_statcast(end_dt)
    metrics = compute_advanced_metrics(pitches)
    metrics = attach_names(metrics)
    metrics.to_csv("data/advanced_batter_metrics_2026.csv", index=False)

    league_avg = metrics[["xba", "k_pct", "contact_rate", "bacon", "xbacon", "hard_hit_pct", "sweet_spot_pct"]].mean()
    league_avg.to_frame(name="league_avg").reset_index(names="metric").to_csv(
        "data/league_avg_batter_metrics_2026.csv", index=False
    )

    print(f"Wrote {len(metrics)} rows to data/advanced_batter_metrics_2026.csv")
    print("\nLeague averages:")
    print(league_avg.to_string())
    print("\nTop 10 by xBA:")
    print(metrics.sort_values("xba", ascending=False).head(10)[
        ["player_name", "ba", "xba", "k_pct", "bacon", "xbacon", "hard_hit_pct"]
    ].to_string(index=False))


if __name__ == "__main__":
    main()

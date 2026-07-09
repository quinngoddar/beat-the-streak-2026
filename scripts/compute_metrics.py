"""
Compute the Deephaven blog's core Beat-the-Streak metrics (GWH, PAA, BA, GWHP)
as season-to-date aggregates per player, inside the live Deephaven session, and
check whether PAA correlates with BA better than GWHP does -- reproducing the
blog's finding (PAA vs BA r^2=0.966, GWHP vs BA r^2=0.583) on 2026 data.
"""
import numpy as np
import pyarrow as pa
from pydeephaven import Session

DH_SCRIPT = """
from deephaven import agg

aggs = [
    agg.sum_(["hits_sum = hits"]),
    agg.sum_(["ab_sum = ab"]),
    agg.sum_(["pa_sum = pa"]),
    agg.sum_(["gwh_sum = gwh"]),
    agg.count_("games"),
]

season_player_summary_2026 = (
    batting_game_logs_2026
    .agg_by(aggs, by=["player_name"])
    .update([
        "PAA = (double)hits_sum / pa_sum",
        "BA = (double)hits_sum / ab_sum",
        "GWHP = (double)gwh_sum / games",
    ])
    .where("ab_sum > 50")
    .sort_descending("BA")
)
"""


def main():
    session = Session(
        host="localhost",
        port=10000,
        auth_type="io.deephaven.authentication.psk.PskAuthenticationHandler",
        auth_token="deephaven123",
    )
    session.run_script(DH_SCRIPT)

    summary_table = session.open_table("season_player_summary_2026")
    arrow_tbl = summary_table.to_arrow()
    df = arrow_tbl.to_pandas()
    print(f"Qualified players (>50 AB): {len(df)}")
    print(df.head(10)[["player_name", "games", "ab_sum", "PAA", "BA", "GWHP"]])

    r_paa_ba = np.corrcoef(df["PAA"], df["BA"])[0, 1]
    r_gwhp_ba = np.corrcoef(df["GWHP"], df["BA"])[0, 1]
    print()
    print(f"PAA vs BA:   r={r_paa_ba:.3f}  r^2={r_paa_ba**2:.3f}  (blog found r^2=0.966)")
    print(f"GWHP vs BA:  r={r_gwhp_ba:.3f}  r^2={r_gwhp_ba**2:.3f}  (blog found r^2=0.583)")

    session.close()


if __name__ == "__main__":
    main()

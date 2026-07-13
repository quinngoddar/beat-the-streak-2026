"""
Compute the Deephaven blog's core Beat-the-Streak metrics (GWH, PAA, BA, GWHP)
as season-to-date aggregates per player, inside the live Deephaven session, and
check whether PAA correlates with BA better than GWHP does -- reproducing the
blog's finding (PAA vs BA r^2=0.966, GWHP vs BA r^2=0.583) on 2026 data.

season_player_summary_2026 is filtered to real MLB batting-title qualification:
an average of 3.1 plate appearances per team game (the actual rule that
produces "502 PA" over a full 162-game season). Mid-season, that scales down
to however many games teams have actually played so far. We don't track which
specific team each batter is on, so we use the LEAGUE-WIDE MEDIAN of team
games played to date as the games-scheduled basis -- teams only differ by a
game or two at any point in the season, so this is a close stand-in for each
team's own game count without needing a batter-to-team mapping.
"""
import numpy as np
import pandas as pd
from pydeephaven import Session

MLB_PA_PER_TEAM_GAME = 3.1

DH_SCRIPT_TEMPLATE = """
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
        "QualifyingPA = __QUALIFYING_PA__",
        "MedianTeamGames = __MEDIAN_TEAM_GAMES__",
    ])
    .where("pa_sum >= __QUALIFYING_PA__")
    .sort_descending("BA")
)
"""


def _compute_qualifying_pa() -> tuple[float, int]:
    df = pd.read_csv("data/batting_game_logs_2026.csv")
    games = df[["game_pk", "home_team", "away_team"]].drop_duplicates()
    home_counts = games.groupby("home_team").size()
    away_counts = games.groupby("away_team").size()
    team_games = home_counts.add(away_counts, fill_value=0)
    median_team_games = int(team_games.median())
    qualifying_pa = round(median_team_games * MLB_PA_PER_TEAM_GAME, 1)
    return qualifying_pa, median_team_games


def main():
    qualifying_pa, median_team_games = _compute_qualifying_pa()
    script = (
        DH_SCRIPT_TEMPLATE
        .replace("__QUALIFYING_PA__", str(qualifying_pa))
        .replace("__MEDIAN_TEAM_GAMES__", str(median_team_games))
    )

    session = Session(
        host="localhost",
        port=10000,
        auth_type="io.deephaven.authentication.psk.PskAuthenticationHandler",
        auth_token="deephaven123",
    )
    session.run_script(script)

    summary_table = session.open_table("season_player_summary_2026")
    arrow_tbl = summary_table.to_arrow()
    df = arrow_tbl.to_pandas()
    print(
        f"MLB batting-title qualification: {MLB_PA_PER_TEAM_GAME} PA/team game x "
        f"{median_team_games} median team games played = {qualifying_pa} PA"
    )
    print(f"Qualified players (>= {qualifying_pa} PA): {len(df)}")
    print(df.head(10)[["player_name", "games", "ab_sum", "pa_sum", "PAA", "BA", "GWHP"]])

    r_paa_ba = np.corrcoef(df["PAA"], df["BA"])[0, 1]
    r_gwhp_ba = np.corrcoef(df["GWHP"], df["BA"])[0, 1]
    print()
    print(f"PAA vs BA:   r={r_paa_ba:.3f}  r^2={r_paa_ba**2:.3f}  (blog found r^2=0.966)")
    print(f"GWHP vs BA:  r={r_gwhp_ba:.3f}  r^2={r_gwhp_ba**2:.3f}  (blog found r^2=0.583)")

    session.close()


if __name__ == "__main__":
    main()

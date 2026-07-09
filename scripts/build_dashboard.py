"""
Build the three-panel interactive dashboard inside the live Deephaven session:
  1. season_trend_chart   -- 7-day rolling league batting average, 2026 season-to-date
  2. leaderboard_chart    -- current top picks by trailing 10-game PAA
  3. backfit_streak_chart -- the simulated streak length over time from our backfit model

Assumes batting_game_logs_2026, current_leaderboard_2026, and
backfit_daily_picks_2026 are already bound in the session (see
load_into_deephaven.py and build_leaderboard.py).
"""
from pydeephaven import Session

DH_SCRIPT = """
from deephaven import agg
from deephaven.updateby import rolling_avg_tick
import deephaven.plot.express as dx

# --- 1. Season trend: 7-day rolling league batting average ---
daily_ba = (
    batting_game_logs_2026
    .agg_by([agg.sum_(["hits_sum = hits"]), agg.sum_(["ab_sum = ab"])], by=["game_date"])
    .update(["BA = (double)hits_sum / ab_sum"])
    .sort("game_date")
    .update_by(rolling_avg_tick(cols=["RollingBA = BA"], rev_ticks=7))
)
season_trend_chart = dx.line(
    daily_ba, x="game_date", y="RollingBA",
    title="2026 MLB League Batting Average (7-day rolling)",
)

# --- 2. Leaderboard: who the model would pick tomorrow ---
leaderboard_sorted = current_leaderboard_2026.sort("rank")
leaderboard_chart = dx.bar(
    leaderboard_sorted, x="player_name", y="trailing_paa",
    title="Current top picks (trailing 10-game PAA, min 20 PA)",
)

# --- 3. Backfit streak simulation over time ---
backfit_streak_chart = dx.area(
    backfit_daily_picks_2026, x="game_date", y="streak_after_pick",
    title="Backfit Beat-the-Streak simulation (longest run so far)",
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
    print("Created season_trend_chart, leaderboard_chart, backfit_streak_chart in Deephaven.")
    session.close()


if __name__ == "__main__":
    main()

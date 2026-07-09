"""
Assemble the full Beat the Streak 2026 dashboard using deephaven.ui, combining
every section built so far into one cohesive, interactive app:

  Row 1: Top 5 hit picks tonight | Worst 5 starting pitchers tonight | Recent lineup changes
         (each ranked list; click "Why these picks?" for detail)
  Row 2: "Hindsight 20/20" -- obvious season-BA picks, real 2-pick hedge rule (last 26 days)
  Row 3: Season trend | Current leaderboard | Backfit streak simulation

Every chart is built from a table that's passed through .select() first, even
if it's just a light .view()/.sort() of an Arrow-imported table: charts built
directly on an imported table (or a mere sort/view of one) silently render
empty, even though the underlying data is correct -- .select() forces
Deephaven to fully rebuild the columns, which fixes it. Charts built from
tables computed via agg_by/update_by (like the season trend) don't need this,
but it's applied everywhere below for safety.

Assumes all the underlying tables are already bound in the session from the
earlier fetch/build scripts (batting_game_logs_2026, current_leaderboard_2026,
backfit_daily_picks_2026, top5_tonight, worst5_pitchers_tonight,
hindsight_2020_26d, scratch_log).
"""
from pydeephaven import Session

DH_SCRIPT = """
from deephaven import agg, ui
from deephaven.updateby import rolling_avg_tick
import deephaven.plot.express as dx

# ---------- Row 1: tonight's picks ----------

top5_simple = top5_tonight.view(["rank", "batter_name", "team", "opponent"]).select()
top5_detail_chart = dx.bar(
    top5_tonight.select(), x="batter_name", y="trailing_paa",
    title="Top 5 tonight -- trailing 10-game PAA",
)

top5_box = ui.panel(
    ui.flex(
        ui.table(top5_simple, show_search=False, density="compact"),
        ui.dialog_trigger(
            ui.action_button("Why these picks?"),
            ui.dialog(
                ui.heading("Reasoning: trailing 10-game form (min 30 trailing PA, min 75 season PA)"),
                ui.content(ui.table(top5_tonight, show_search=False), top5_detail_chart),
            ),
            type="popover",
        ),
        direction="column",
        gap="size-100",
    ),
    title="Top 5 Hit Picks Tonight",
)

worst5_simple = worst5_pitchers_tonight.view(["rank", "pitcher_name", "team", "opponent"]).select()
worst5_detail_chart = dx.bar(
    worst5_pitchers_tonight.select(), x="pitcher_name", y="paa_allowed",
    title="Worst 5 tonight -- season PAA allowed",
)

worst5_box = ui.panel(
    ui.flex(
        ui.table(worst5_simple, show_search=False, density="compact"),
        ui.dialog_trigger(
            ui.action_button("Why these picks?"),
            ui.dialog(
                ui.heading("Reasoning: season-to-date hits allowed per PA faced"),
                ui.content(ui.table(worst5_pitchers_tonight, show_search=False), worst5_detail_chart),
            ),
            type="popover",
        ),
        direction="column",
        gap="size-100",
    ),
    title="Worst 5 Starting Pitchers Tonight",
)

changes_box = ui.panel(
    ui.table(scratch_log.select(), show_search=False, density="compact")
    if scratch_log.size > 0
    else ui.text("No lineup changes detected since picks were last refreshed."),
    title="Recent Lineup Changes (Scratch Check)",
)

# ---------- Row 2: Hindsight 20/20 ----------

hindsight_summary_table = hindsight_2020_26d.view(
    ["game_date", "pick_1", "pick_1_hit", "pick_2", "pick_2_hit", "either_hit", "running_streak"]
).select()
hindsight_streak_chart = dx.area(
    hindsight_2020_26d.select(), x="game_date", y="running_streak",
    title="Hindsight 20/20 -- obvious season-BA picks, real 2-pick rule (last 26 days)",
)

hindsight_box = ui.panel(
    ui.flex(
        ui.text(
            "Picking from the simple season batting-average leaderboard -- no deep "
            "research, no advanced stats, just the obvious names anyone could look up "
            "-- using the REAL Beat the Streak rule (only ONE of your two picks needs "
            "a hit) would have produced a real streak over the last 26 days. "
            "Hindsight is 20/20, but it really was that doable."
        ),
        hindsight_streak_chart,
        ui.dialog_trigger(
            ui.action_button("Show day-by-day picks"),
            ui.dialog(
                ui.heading("26-day obvious-picks log"),
                ui.content(ui.table(hindsight_summary_table, show_search=False)),
            ),
            type="popover",
        ),
        direction="column",
        gap="size-100",
    ),
    title="Hindsight 20/20",
)

# ---------- Row 3: season analytics (rebuilt fresh here) ----------

daily_ba = (
    batting_game_logs_2026
    .agg_by([agg.sum_(["hits_sum = hits"]), agg.sum_(["ab_sum = ab"])], by=["game_date"])
    .update(["BA = (double)hits_sum / ab_sum"])
    .sort("game_date")
    .update_by(rolling_avg_tick(cols=["RollingBA = BA"], rev_ticks=7))
)
season_trend_box = ui.panel(
    dx.line(daily_ba, x="game_date", y="RollingBA", title="2026 League Batting Average (7-day rolling)"),
    title="Season Trend",
)

leaderboard_view2 = current_leaderboard_2026.sort("rank").select()
leaderboard_box = ui.panel(
    dx.bar(leaderboard_view2, x="player_name", y="trailing_paa", title="Current top picks (trailing 10-game PAA)"),
    title="Leaderboard",
)

backfit_view = backfit_daily_picks_2026.select()
backfit_box = ui.panel(
    dx.area(backfit_view, x="game_date", y="streak_after_pick", title="Backfit simulation (season-long)"),
    title="Backfit Streak",
)

# ---------- Assemble ----------

bts_dashboard = ui.dashboard(
    ui.column(
        ui.row(top5_box, worst5_box, changes_box, height=3),
        ui.row(hindsight_box, height=2),
        ui.row(season_trend_box, leaderboard_box, backfit_box, height=2),
    )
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
    print("Created bts_dashboard in Deephaven.")
    session.close()


if __name__ == "__main__":
    main()

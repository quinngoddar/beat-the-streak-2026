"""
Assemble the full Beat the Streak 2026 dashboard using deephaven.ui, combining
every section built so far into one cohesive, interactive app:

  Row 1: Top 5 hit picks tonight | Worst 3 starting pitchers tonight
         (each a simple ranked list; click "Why these picks?" for detail)
  Row 2: "It's That Easy" -- 26-day superstar streak (both-picks-must-hit)
  Row 3: Season trend | Current leaderboard | Backfit streak simulation

Assumes all the underlying tables are already bound in the session from the
earlier fetch/build scripts (batting_game_logs_2026, current_leaderboard_2026,
backfit_daily_picks_2026, top5_tonight, worst3_pitchers_tonight,
superstar_streak_26d).
"""
from pydeephaven import Session

DH_SCRIPT = """
from deephaven import agg, ui
from deephaven.updateby import rolling_avg_tick
import deephaven.plot.express as dx

# ---------- Row 1: tonight's picks ----------

top5_simple = top5_tonight.view(["rank", "batter_name", "team", "opponent"])
top5_detail_chart = dx.bar(
    top5_tonight, x="batter_name", y="trailing_paa",
    title="Top 5 tonight -- trailing 10-game PAA",
)

top5_box = ui.panel(
    ui.flex(
        ui.table(top5_simple, show_search=False, density="compact"),
        ui.dialog_trigger(
            ui.action_button("Why these picks?"),
            ui.dialog(
                ui.heading("Reasoning: trailing 10-game form"),
                ui.content(ui.table(top5_tonight, show_search=False), top5_detail_chart),
            ),
            type="popover",
        ),
        direction="column",
        gap="size-100",
    ),
    title="Top 5 Hit Picks Tonight",
)

worst3_simple = worst3_pitchers_tonight.view(["rank", "pitcher_name", "team", "opponent"])
worst3_detail_chart = dx.bar(
    worst3_pitchers_tonight, x="pitcher_name", y="paa_allowed",
    title="Worst 3 tonight -- season PAA allowed",
)

worst3_box = ui.panel(
    ui.flex(
        ui.table(worst3_simple, show_search=False, density="compact"),
        ui.dialog_trigger(
            ui.action_button("Why these picks?"),
            ui.dialog(
                ui.heading("Reasoning: season-to-date hits allowed per PA faced"),
                ui.content(ui.table(worst3_pitchers_tonight, show_search=False), worst3_detail_chart),
            ),
            type="popover",
        ),
        direction="column",
        gap="size-100",
    ),
    title="Worst 3 Starting Pitchers Tonight",
)

# ---------- Row 2: It's That Easy ----------

easy_summary_table = superstar_streak_26d.view(
    ["game_date", "pick_1", "pick_1_hit", "pick_2", "pick_2_hit", "both_hit", "running_streak"]
)
easy_streak_chart = dx.area(
    superstar_streak_26d, x="game_date", y="running_streak",
    title="It's That Easy -- superstars only, BOTH picks must hit (last 26 days)",
)

its_that_easy_box = ui.panel(
    ui.flex(
        ui.text(
            "Picking only recognizable superstars (Ohtani, Judge, Soto, etc.), "
            "2 per day, requiring BOTH to get a hit -- exactly like a real "
            "Beat the Streak double-pick day. Even with the biggest names in "
            "the game, this breaks constantly. It is not, in fact, that easy."
        ),
        easy_streak_chart,
        ui.dialog_trigger(
            ui.action_button("Show day-by-day picks"),
            ui.dialog(
                ui.heading("26-day superstar log"),
                ui.content(ui.table(easy_summary_table, show_search=False)),
            ),
            type="popover",
        ),
        direction="column",
        gap="size-100",
    ),
    title="It's That Easy (Turns Out It Isn't)",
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

leaderboard_view2 = current_leaderboard_2026.sort("rank")
leaderboard_box = ui.panel(
    dx.bar(leaderboard_view2, x="player_name", y="trailing_paa", title="Current top picks (trailing 10-game PAA)"),
    title="Leaderboard",
)

backfit_box = ui.panel(
    dx.area(backfit_daily_picks_2026, x="game_date", y="streak_after_pick", title="Backfit simulation (season-long)"),
    title="Backfit Streak",
)

# ---------- Recent lineup changes (failsafe log) ----------

changes_box = ui.panel(
    ui.table(scratch_log, show_search=False, density="compact")
    if scratch_log.size > 0
    else ui.text("No lineup changes detected since picks were last refreshed."),
    title="Recent Lineup Changes (Scratch Check)",
)

# ---------- Assemble ----------

bts_dashboard = ui.dashboard(
    ui.column(
        ui.row(top5_box, worst3_box, changes_box, height=2),
        ui.row(its_that_easy_box, height=2),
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

"""
Assemble the full Beat the Streak 2026 dashboard using deephaven.ui, combining
every section built so far into one cohesive, interactive app:

  Row 0: Last updated timestamp
  Row 1: Top 5 hit picks tonight | Worst 5 starting pitchers tonight | Track Record
         (each ranked list; click "Why these picks?" for a full-size detail modal)
  Row 2: "In Hindsight" -- real jersey-sales-popular picks, BOTH must hit (real BTS rule), last 29 days (58 picks, clears the real 57-pick bar)
  Row 3: Season BA Leaders | Who's Hot (vs. league average) | Backfit streak simulation
  Row 4: "Gone With The Wind" -- tonight's top 3 blowing-out parks + best HR matchup in each

Every chart is built from a table that's passed through .select() first, even
if it's just a light .view()/.sort() of an Arrow-imported table: charts built
directly on an imported table (or a mere sort/view of one) silently render
empty, even though the underlying data is correct -- .select() forces
Deephaven to fully rebuild the columns, which fixes it. Charts built from
tables computed via agg_by/update_by (like the season trend) don't need this,
but it's applied everywhere below for safety.

Detail dialogs use type="modal", size="L" (not "popover") so the tables
inside are actually readable -- popovers size to their trigger button and
were too small to show anything useful.

Assumes all the underlying tables are already bound in the session from the
earlier fetch/build scripts (batting_game_logs_2026, current_leaderboard_2026,
backfit_daily_picks_2026, top5_tonight, worst5_pitchers_tonight,
hindsight_2020_26d, hindsight_regulars_2026,
jersey_popularity_pool, pick_track_record, hr_rate_stats_2026, winding_up,
last_updated). Run daily_refresh.py instead of this script directly to
guarantee all of those are fresh.
"""
import pandas as pd
from pydeephaven import Session

DH_SCRIPT = """
from deephaven import agg, ui
from deephaven.updateby import rolling_avg_tick
import deephaven.plot.express as dx
from deephaven.pandas import to_pandas, to_table
import pandas as pd

NO_GAMES_TODAY = __NO_GAMES_TODAY__

# Deephaven's real brand palette (the four colors in their logo mark, per
# deephaven.io/company/brand), used as the dashboard's accent colors
# throughout so it reads as a Deephaven product, not a generic dark theme.
DH_BLUE = "#5E7AFA"  # brightened from Deephaven's official #3A57E1 -- the true
                     # brand blue only has 2.87:1 contrast against our dark
                     # chart background (below the 3:1 visibility floor); this
                     # tint keeps the same hue with real contrast (4.45:1)
DH_CYAN = "#4DCCFA"
DH_PINK = "#F33666"
DH_GOLD = "#FDD041"
DH_BG = "#1e1e24"  # chart canvas background -- kept dark/neutral to match the panel chrome and table header rows, which are theme-controlled and can't be recolored from here
DH_GRID = "rgba(255, 255, 255, 0.08)"

DH_CYAN_SCALE = ["#2C5F7C", DH_CYAN]  # sequential, subtle: closer-toned low -> high value

def _style_generic_bar_chart(figure):
    figure.update_layout(
        plot_bgcolor=DH_BG, paper_bgcolor=DH_BG, font=dict(color="#e6e6e6"),
        coloraxis_showscale=False,
    )
    return figure

# ---------- Row 1: tonight's picks ----------

try:
    _top5_df = to_pandas(top5_tonight.select())
except Exception:
    _top5_df = None

if NO_GAMES_TODAY:
    top5_content = ui.flex(
        ui.heading("NO GAMES TODAY"),
        ui.text("MLB has no games scheduled today (All-Star break/off day) -- picks will resume with the next slate."),
        direction="column", gap="size-100",
    )
elif _top5_df is None or len(_top5_df) == 0:
    top5_content = ui.text(
        "Lineups haven't posted yet for tonight's games -- check back later."
    )
else:
    top5_simple = top5_tonight.view(["rank", "batter_name", "team", "opponent", "source"]).select()
    top5_detail_chart = dx.bar(
        top5_tonight.select(), x="batter_name", y="composite_score",
        title="Top 5 tonight -- composite score (trailing form + matchup + quality metrics)",
        color="composite_score", color_continuous_scale=DH_CYAN_SCALE,
        unsafe_update_figure=_style_generic_bar_chart,
    )
    _team_counts = _top5_df["team"].value_counts()
    _clustered = _team_counts[_team_counts >= 2]
    if len(_clustered) > 0:
        _team = _clustered.index[0]
        _cluster_df = _top5_df[_top5_df["team"] == _team]
        _names = _cluster_df["batter_name"].tolist()
        _opponent = _cluster_df["opponent"].iloc[0]
        _names_str = ", ".join(_names[:-1]) + f", and {_names[-1]}" if len(_names) > 2 else " and ".join(_names)
        _correlated_risk_text = (
            f"Heads up: With {_names_str} all being {_team} facing the same "
            f"{_opponent} pitcher tonight, be aware that if that pitcher has himself "
            f"a night, you're all walking home together."
        )
    else:
        _correlated_risk_text = (
            "Tonight's top 5 are spread across different games -- no shared-pitcher "
            "risk to worry about today."
        )

    # Doesn't change who's picked -- rank stays purely on individual
    # composite score. This is just a "how good is this specific pairing"
    # readout, since real BTS requires exactly 2 picks/day and their JOINT
    # probability (not just each one's own) is what actually matters for
    # extending a streak.
    if len(_top5_df) >= 2:
        _pick1 = _top5_df[_top5_df["rank"] == 1].iloc[0]
        _pick2 = _top5_df[_top5_df["rank"] == 2].iloc[0]
        _pair_prob = _pick1["prob_hit_game"] * _pick2["prob_hit_game"]
        _same_game = (
            _pick1["team"] == _pick2["team"]
            or _pick1["team"] == _pick2["opponent"]
            or _pick1["opponent"] == _pick2["team"]
        )
        _pairing_text = (
            f"Pairing #1 {_pick1['batter_name']} with #2 {_pick2['batter_name']}: an estimated "
            f"{_pair_prob:.0%} chance both get a hit tonight"
            + (
                ", though they're in the same game, so their outcomes aren't fully independent."
                if _same_game else
                " -- different games, so one pick's outcome doesn't affect the other's."
            )
        )
    else:
        _pairing_text = None

    _predicted_count = (_top5_df["source"] == "predicted").sum()
    if _predicted_count > 0:
        _predicted_text = (
            f"{_predicted_count} of these {len(_top5_df)} pick(s) are marked 'predicted' -- "
            "that team hasn't posted an official lineup yet, so this is our best guess "
            "based on their most recent game, not a confirmed starter. Re-run the refresh "
            "closer to game time to firm these up."
        )
    else:
        _predicted_text = "All 5 picks are from officially confirmed lineups."

    def _top5_reason_line(row):
        source_note = " (predicted lineup, not yet confirmed)" if row["source"] == "predicted" else ""
        matchup_note = row.get("matchup_note")
        # matchup_note already reads as its own complete sentences ("Matchup:
        # ... Underlying skill: ...") -- append as-is, don't re-wrap it.
        matchup_str = f" {matchup_note}" if isinstance(matchup_note, str) and matchup_note else ""
        score_note = f" (composite score: {row['composite_score']:.3f})" if pd.notna(row.get("composite_score")) else ""
        return (
            f"#{row['rank']}: {row['batter_name']} -- {row['team']} vs {row['opponent']}{score_note}. "
            f"Hitting {row['trailing_paa']:.3f} PAA over his last {row['trailing_pa']:.0f} plate "
            f"appearances, with {row['season_pa']:.0f} PA this season overall.{source_note}{matchup_str}"
        )

    top5_reason_lines = ui.flex(
        *[ui.text(_top5_reason_line(row)) for _, row in _top5_df.iterrows()],
        direction="column", gap="size-100",
    )

    top5_content = ui.flex(
        ui.table(top5_simple, show_search=False, density="compact"),
        ui.text(_predicted_text),
        ui.text(_correlated_risk_text),
        *([ui.text(_pairing_text)] if _pairing_text else []),
        ui.dialog_trigger(
            ui.action_button("Why these picks?"),
            ui.dialog(
                ui.heading("Reasoning: trailing 10-game form (min 30 trailing PA, min 75 season PA)"),
                ui.content(
                    ui.flex(
                        top5_reason_lines,
                        top5_detail_chart,
                        direction="column",
                        gap="size-200",
                    )
                ),
                size="L",
                width="90vw",
                max_width="1600px",
            ),
            type="modal",
        ),
        direction="column",
        gap="size-100",
    )

top5_box = ui.flex(
    ui.heading("Top 5 Hit Picks Tonight"),
    top5_content,
    direction="column", gap="size-100",
)

try:
    _worst5_size = worst5_pitchers_tonight.size
except Exception:
    _worst5_size = 0

if NO_GAMES_TODAY:
    worst5_content = ui.flex(
        ui.heading("NO GAMES TODAY"),
        ui.text("MLB has no games scheduled today (All-Star break/off day) -- picks will resume with the next slate."),
        direction="column", gap="size-100",
    )
elif _worst5_size == 0:
    worst5_content = ui.text(
        "No probable pitchers posted yet for tonight's games -- check back later."
    )
else:
    worst5_simple = worst5_pitchers_tonight.view(["rank", "pitcher_name", "team", "opponent"]).select()
    worst5_detail_chart = dx.bar(
        worst5_pitchers_tonight.select(), x="pitcher_name", y="paa_allowed",
        title="Worst 5 tonight -- season PAA allowed",
        color="paa_allowed", color_continuous_scale=DH_CYAN_SCALE,
        unsafe_update_figure=_style_generic_bar_chart,
    )
    _worst5_df = to_pandas(worst5_pitchers_tonight.select())

    def _worst5_reason_line(row):
        profile_note = row.get("pitcher_profile_note")
        profile_str = f" Profile: {profile_note}." if isinstance(profile_note, str) and profile_note else ""
        return (
            f"#{row['rank']}: {row['pitcher_name']} -- {row['team']} vs {row['opponent']}. "
            f"Opponents are hitting {row['paa_allowed']:.3f} per plate appearance and "
            f"{row['baa']:.3f} batting average against him, over {row['batters_faced']:.0f} "
            f"batters faced this season.{profile_str}"
        )

    worst5_reason_lines = ui.flex(
        *[ui.text(_worst5_reason_line(row)) for _, row in _worst5_df.iterrows()],
        direction="column", gap="size-100",
    )

    worst5_content = ui.flex(
        ui.table(worst5_simple, show_search=False, density="compact"),
        ui.dialog_trigger(
            ui.action_button("Why these picks?"),
            ui.dialog(
                ui.heading("Reasoning: season-to-date hits allowed per PA faced"),
                ui.content(
                    ui.flex(
                        worst5_reason_lines,
                        worst5_detail_chart,
                        direction="column",
                        gap="size-200",
                    )
                ),
                size="L",
                width="90vw",
                max_width="1600px",
            ),
            type="modal",
        ),
        direction="column",
        gap="size-100",
    )

worst5_box = ui.flex(
    ui.heading("Worst 5 Pitchers Tonight"),
    worst5_content,
    direction="column", gap="size-100",
)

try:
    _track_df = to_pandas(pick_track_record.select())
except Exception:
    _track_df = None

_resolved = _track_df[_track_df["result"] != "Did not play"] if _track_df is not None and len(_track_df) else pd.DataFrame()

if len(_resolved) == 0:
    track_record_content = ui.text(
        "Tracking started today -- picks get scored against real results the day "
        "after they're made, so check back tomorrow to see the first results."
    )
else:
    _rank1 = _resolved[_resolved["rank"] == 1]
    _rank1_hits = int(_rank1["hit"].sum())
    _rank1_total = len(_rank1)
    _overall_hits = int(_resolved["hit"].sum())
    _overall_total = len(_resolved)
    _nights = _resolved["pick_date"].nunique()

    _summary_text = (
        f"Our #1 pick has hit in {_rank1_hits} of {_rank1_total} resolved nights "
        f"({_rank1_hits / _rank1_total:.0%}). All top-5 picks combined: "
        f"{_overall_hits} of {_overall_total} ({_overall_hits / _overall_total:.0%}) across "
        f"{_nights} night(s) tracked so far. Scratched/did-not-play picks are excluded, "
        f"not counted as misses."
    )
    _history_df = _resolved.copy().sort_values("pick_date", ascending=False)
    _history_df["_date_label"] = pd.to_datetime(_history_df["pick_date"]).dt.strftime("%b %-d")

    def _track_day_line(date_label, day_df):
        parts = []
        for _, row in day_df.sort_values("rank").iterrows():
            mark = "✅" if row["hit"] == 1 else "❌"
            parts.append(f"#{row['rank']} {row['batter_name']} {mark}")
        return f"{date_label}:  " + "   ".join(parts)

    track_record_day_list = ui.flex(
        *[
            ui.text(_track_day_line(date_label, day_df))
            for date_label, day_df in _history_df.groupby("_date_label", sort=False)
        ],
        direction="column",
        gap="size-50",
    )

    track_record_content = ui.flex(
        ui.text(_summary_text),
        track_record_day_list,
        direction="column",
        gap="size-100",
    )

track_record_box = ui.flex(
    ui.heading("Track Record"),
    track_record_content,
    direction="column", gap="size-100",
)

# ---------- Row 2: In Hindsight ----------

def _style_hindsight_regulars_chart(figure):
    figure.update_layout(
        plot_bgcolor=DH_BG, paper_bgcolor=DH_BG,
        font=dict(color="#e6e6e6", size=13),
        title=dict(font=dict(size=16)),
        margin=dict(l=80, r=40, t=70, b=60),
        coloraxis_showscale=False,
        xaxis=dict(tickfont=dict(size=13), gridcolor=DH_GRID),
        yaxis=dict(
            title=dict(font=dict(size=15)), tickfont=dict(size=13),
            gridcolor=DH_GRID, automargin=True,
        ),
    )
    return figure

hindsight_regulars_chart = dx.bar(
    hindsight_regulars_2026.sort_descending("days_picked").select(),
    x="player_name", y="days_picked",
    title="Meet your regulars -- how many of the 29 days each popular player carried",
    color="days_picked", color_continuous_scale=DH_CYAN_SCALE,
    unsafe_update_figure=_style_hindsight_regulars_chart,
)

_hindsight_df = to_pandas(hindsight_2020_26d.sort("game_date").select())
_hindsight_df["_date_label"] = _hindsight_df["game_date"].dt.strftime("%b %-d")
_hindsight_df["pick_1_result"] = _hindsight_df["pick_1_hit"].map({1: "Hit", 0: "Miss"})
_hindsight_df["pick_2_result"] = _hindsight_df["pick_2_hit"].map({1: "Hit", 0: "Miss"})
_hindsight_final_streak = int(_hindsight_df["correct_picks_streak"].iloc[-1])
_hindsight_final_date = _hindsight_df["game_date"].iloc[-1]

CHART_BG = DH_BG
CHART_GRID = DH_GRID
CHART_BLUE = DH_BLUE

def _style_hindsight_chart(figure):
    # Same treatment as the Backfit Streak chart: a rising streak-length area
    # instead of a grid of identical dots -- since every day here is a hit,
    # the old "wall of checkmarks" scatter was just 58 identical green dots
    # and conveyed nothing. A climbing line to 58, with the real 57-pick
    # win line marked, actually shows the achievement.
    figure.update_traces(
        line=dict(shape="linear", width=2.75, color=CHART_BLUE),
        fill="tozeroy",
        fillgradient=dict(
            type="vertical",
            colorscale=[[0, "rgba(58, 87, 225, 0)"], [1, "rgba(58, 87, 225, 0.45)"]],
        ),
        customdata=_hindsight_df[["pick_1", "pick_1_result", "pick_2", "pick_2_result"]].to_numpy(),
        hovertemplate=(
            "<b>%{x|%b %-d, %Y}</b><br>"
            "Pick 1: %{customdata[0]} (%{customdata[1]})<br>"
            "Pick 2: %{customdata[2]} (%{customdata[3]})<br>"
            "Correct picks in a row: %{y}"
            "<extra></extra>"
        ),
    )
    figure.add_hline(
        y=57, line_width=1.5, line_dash="dot", line_color=DH_PINK,
        annotation_text="57 needed to win", annotation_position="bottom left",
        annotation_font_color="white", annotation_bgcolor="rgba(0,0,0,0.75)",
        annotation_bordercolor=DH_PINK, annotation_borderwidth=1,
    )
    figure.add_annotation(
        xref="paper", yref="paper", x=0.98, y=0.95, xanchor="right", yanchor="top",
        text=f"{_hindsight_final_streak} correct picks -- clears the 57-pick bar to win!",
        showarrow=False,
        font=dict(color="white", size=13), bgcolor="rgba(0,0,0,0.75)",
        bordercolor=DH_CYAN, borderwidth=1, borderpad=8,
    )
    figure.update_layout(
        plot_bgcolor=CHART_BG, paper_bgcolor=CHART_BG,
        font=dict(color="#e6e6e6", size=13),
        title=dict(font=dict(size=16)),
        margin=dict(l=80, r=40, t=70, b=60),
        xaxis=dict(
            title=dict(text="Game Date", font=dict(size=15)),
            tickfont=dict(size=13),
            gridcolor=CHART_GRID, zerolinecolor=CHART_GRID, showgrid=True,
            # Categorical, not a true time scale -- the picks window can skip
            # days (All-Star break, off days), which would otherwise compress
            # that segment's slope on a real date axis and read as a kink.
            type="category",
        ),
        yaxis=dict(
            title=dict(text="Correct Picks in a Row", font=dict(size=15)),
            tickfont=dict(size=13),
            gridcolor=CHART_GRID, zerolinecolor=CHART_GRID,
            automargin=True, showgrid=True, range=[0, max(_hindsight_final_streak * 1.15, 62)],
        ),
    )
    return figure

_hindsight_chart_table = to_table(_hindsight_df)

hindsight_progression_chart = dx.area(
    _hindsight_chart_table, x="_date_label", y="correct_picks_streak",
    title="29 Day Progression",
    color_discrete_sequence=[DH_BLUE],
    unsafe_update_figure=_style_hindsight_chart,
)

def _pick_line(row):
    mark1 = "✅" if row["pick_1_hit"] else "❌"
    mark2 = "✅" if row["pick_2_hit"] else "❌"
    return f"{row['_date_label']}:  {row['pick_1']} {mark1}   &   {row['pick_2']} {mark2}"

hindsight_day_list = ui.flex(
    *[ui.text(_pick_line(row)) for _, row in _hindsight_df.iterrows()],
    direction="column",
    gap="size-50",
)

HINDSIGHT_FULL_DESCRIPTION_P1 = "BTS is supposed to be difficult... even for the best data analysts in the world."
HINDSIGHT_FULL_DESCRIPTION_P2 = (
    "Here's how you could've “beat the streak” in the last 29 days using only "
    "the MLB's most popular players according to official jersey sales and zero stats."
)

hindsight_box = ui.panel(
    ui.flex(
        ui.flex(
            ui.text("Pick Your Favorites, Beat The Streak"),
            ui.dialog_trigger(
                ui.action_button("What does this show?"),
                ui.dialog(
                    ui.heading("In Hindsight"),
                    ui.content(
                        ui.flex(
                            ui.text(HINDSIGHT_FULL_DESCRIPTION_P1),
                            ui.text(HINDSIGHT_FULL_DESCRIPTION_P2),
                            direction="column", gap="size-150",
                        )
                    ),
                    size="M",
                ),
                type="modal",
            ),
            direction="row", gap="size-100", align_items="center", justify_content="center",
        ),
        ui.flex(
            hindsight_progression_chart, hindsight_regulars_chart,
            direction="row", gap="size-100", width="100%", justify_content="center",
            flex_grow=1, align_items="stretch", height="100%",
        ),
        ui.dialog_trigger(
            ui.action_button("Show day-by-day picks"),
            ui.dialog(
                ui.heading("29 days, 58 correct picks, clearing BTS's 57-pick bar to win"),
                ui.content(hindsight_day_list),
                size="L",
            ),
            type="modal",
        ),
        direction="column",
        gap="size-100",
        height="100%",
    ),
    title="In Hindsight",
)

# ---------- Row 3: season analytics (rebuilt fresh here) ----------

ba_leaders_view = (
    official_ba_leaders_2026
    .view(["rank", "player_name", "team", "BA", "PAA", "games"])
    .sort("rank")
    .head(15)
    .select()
)
BA_LEADERS_FULL_DESCRIPTION = (
    "Season batting average leaders, straight from MLB's own official "
    "leaderboard (same source ESPN/MLB.com use, so rank and BA always match "
    "the real thing) -- with our own PAA metric attached on top. The stable, "
    "full-season picture, as opposed to Who's Hot's last-10-games form."
)

season_trend_box = ui.flex(
    ui.heading("Season BA Leaders"),
    ui.flex(
        ui.text("MLB's real official batting-average leaders, with our own PAA attached."),
        ui.dialog_trigger(
            ui.action_button("What does this show?"),
            ui.dialog(
                ui.heading("Season BA Leaders"),
                ui.content(ui.text(BA_LEADERS_FULL_DESCRIPTION)),
                size="M",
            ),
            type="modal",
        ),
        direction="row", gap="size-100", align_items="center",
    ),
    ui.table(ba_leaders_view, show_search=False),
    direction="column",
    gap="size-100",
)

league_avg_row = batting_game_logs_2026.agg_by(
    [agg.sum_(["hits_sum = hits"]), agg.sum_(["pa_sum = pa"])]
).update(["LeagueAvgPAA = (double)hits_sum / pa_sum"])
league_avg_paa = to_pandas(league_avg_row)["LeagueAvgPAA"][0]

leaderboard_view2 = current_leaderboard_2026.sort("rank").select()

def _add_league_avg_line(figure):
    figure.add_hline(
        y=league_avg_paa, line_width=2, line_dash="dash", line_color=DH_PINK,
        annotation_text=f"MLB avg PAA ({league_avg_paa:.3f})", annotation_position="bottom right",
        annotation_font_color="white", annotation_bgcolor="rgba(0,0,0,0.75)",
        annotation_bordercolor=DH_PINK, annotation_borderwidth=1,
    )
    figure.update_layout(
        plot_bgcolor=DH_BG, paper_bgcolor=DH_BG, font=dict(color="#e6e6e6"),
        coloraxis_showscale=False,
    )
    return figure

WHOS_HOT_FULL_DESCRIPTION = (
    "This display shows whose swinging it the best in baseball over the "
    "last 10 games relative to the MLB average."
)

leaderboard_box = ui.flex(
    ui.heading("Who's Hot"),
    ui.flex(
        ui.text(f"Hitters running hottest over their last 10 games, vs. the {league_avg_paa:.3f} MLB average."),
        ui.dialog_trigger(
            ui.action_button("What does this show?"),
            ui.dialog(
                ui.heading("Who's Hot"),
                ui.content(ui.text(WHOS_HOT_FULL_DESCRIPTION)),
                size="M",
            ),
            type="modal",
        ),
        direction="row", gap="size-100", align_items="center",
    ),
    dx.bar(
        leaderboard_view2, x="player_name", y="trailing_paa",
        title="Current top picks vs. MLB average (trailing 10-game PAA)",
        color="trailing_paa", color_continuous_scale=DH_CYAN_SCALE,
        unsafe_update_figure=_add_league_avg_line,
    ),
    direction="column",
    gap="size-100",
)

backfit_view = backfit_daily_picks_2026.update(["Result = gwh == 1 ? `Hit` : `Miss`"]).select()
_backfit_df = to_pandas(backfit_view).sort_values("game_date").reset_index(drop=True)
_backfit_longest = int(_backfit_df["streak_after_pick"].max())
_backfit_peak = _backfit_df[_backfit_df["streak_after_pick"] == _backfit_longest].iloc[-1]

BACKFIT_BG = DH_BG
BACKFIT_GRID = DH_GRID
BACKFIT_BLUE = DH_BLUE
_backfit_y_max = _backfit_longest * 1.35  # headroom so the peak annotation never collides with the title

def _style_backfit_chart(figure):
    # Single-hue sequential fill (trend over time, one series) instead of the
    # old red/green dot-per-pick scatter -- a running streak-length area reads
    # at a glance instead of forcing the eye to count individual dots. Spline
    # smoothing rounds off the sharp up/down peaks; the exact day-by-day
    # numbers are still exposed via the hover tooltip and the "Show every
    # pick" list below, so nothing is hidden by the smoothing.
    figure.update_traces(
        line=dict(shape="spline", smoothing=0.4, width=2.75, color=BACKFIT_BLUE),
        fill="tozeroy",
        fillgradient=dict(
            type="vertical",
            colorscale=[[0, "rgba(58, 87, 225, 0)"], [1, "rgba(58, 87, 225, 0.45)"]],
        ),
        customdata=_backfit_df[["player_name", "trailing_paa", "composite_score", "Result"]].to_numpy(),
        hovertemplate=(
            "<b>%{x|%b %-d, %Y}</b><br>"
            "Pick: %{customdata[0]}<br>"
            "PAA that day: %{customdata[1]:.3f}<br>"
            "Composite score: %{customdata[2]:.3f}<br>"
            "Result: %{customdata[3]}<br>"
            "Streak after pick: %{y}"
            "<extra></extra>"
        ),
    )
    figure.add_annotation(
        x=_backfit_peak["game_date"], y=_backfit_longest,
        text=f"Longest run: {_backfit_longest} games ({_backfit_peak['player_name']})",
        showarrow=True, arrowhead=2, arrowcolor=DH_CYAN, arrowwidth=1.5,
        ax=0, ay=-45, yanchor="bottom",
        font=dict(color="white", size=13), bgcolor="rgba(0,0,0,0.75)",
        bordercolor=DH_CYAN, borderwidth=1, borderpad=8,
    )
    figure.update_layout(
        height=600,
        plot_bgcolor=BACKFIT_BG,
        paper_bgcolor=BACKFIT_BG,
        font=dict(color="#e6e6e6", size=13),
        title=dict(font=dict(size=16)),
        margin=dict(l=80, r=40, t=70, b=60),
        xaxis=dict(
            title=dict(text="Game Date", font=dict(size=15)),
            tickfont=dict(size=13),
            gridcolor=BACKFIT_GRID, zerolinecolor=BACKFIT_GRID, showgrid=True,
        ),
        yaxis=dict(
            title=dict(text="Consecutive Correct Picks", font=dict(size=15)),
            tickfont=dict(size=13),
            gridcolor=BACKFIT_GRID, zerolinecolor=BACKFIT_GRID,
            automargin=True, showgrid=True, range=[0, _backfit_y_max],
        ),
    )
    return figure

backfit_streak_chart = dx.area(
    backfit_view, x="game_date", y="streak_after_pick",
    title="Backfit streak length over the season -- composite score (trailing form + Baseball Savant metrics)",
    color_discrete_sequence=[DH_BLUE],
    unsafe_update_figure=_style_backfit_chart,
)

_backfit_streaks_df = to_pandas(backfit_top_streaks.select())
_backfit_streaks_df["start_date"] = pd.to_datetime(_backfit_streaks_df["start_date"]).dt.strftime("%Y-%m-%d")
_backfit_streaks_df["end_date"] = pd.to_datetime(_backfit_streaks_df["end_date"]).dt.strftime("%Y-%m-%d")
backfit_streaks_view = to_table(_backfit_streaks_df)

_backfit_df["_date_label"] = _backfit_df["game_date"].dt.strftime("%b %-d")

def _backfit_pick_line(row):
    mark = "✅" if row["gwh"] == 1 else "❌"
    return (
        f"{row['_date_label']}:  {row['player_name']} {mark}   "
        f"(PAA that day: {row['trailing_paa']:.3f}, composite score: {row['composite_score']:.3f})"
    )

backfit_day_list = ui.flex(
    *[ui.text(_backfit_pick_line(row)) for _, row in _backfit_df.iterrows()],
    direction="column",
    gap="size-50",
)

_backfit_hits = int(_backfit_df["gwh"].sum())
_backfit_total = len(_backfit_df)
_backfit_hit_rate = _backfit_hits / _backfit_total

BACKFIT_FULL_DESCRIPTION = (
    "Based on the criteria outlined in “Top 5 Hit Picks Tonight,” this chart "
    "tracks how accurate this model has been this season.  Thus far, the "
    f"model had picked correctly {_backfit_hits} out of {_backfit_total} "
    f"attempts, with its longest streak being {_backfit_longest} games"
)

backfit_box = ui.flex(
    ui.heading("Backfit Streak"),
    ui.flex(
        ui.text(f"Success Rate: {_backfit_hit_rate:.1%}  |    Longest Streak: {_backfit_longest}"),
        ui.dialog_trigger(
            ui.action_button("What does this show?"),
            ui.dialog(
                ui.heading("Backfit Streak"),
                ui.content(ui.text(BACKFIT_FULL_DESCRIPTION)),
                size="M",
            ),
            type="modal",
        ),
        direction="row", gap="size-100", align_items="center",
    ),
    backfit_streak_chart,
    ui.table(backfit_streaks_view, show_search=False, density="compact"),
    ui.dialog_trigger(
        ui.action_button("Show every pick"),
        ui.dialog(
            ui.heading("Every daily pick, all season -- player, PAA, and composite score"),
            ui.content(backfit_day_list),
            size="L",
        ),
        type="modal",
    ),
    direction="column",
    gap="size-100",
)

# ---------- Row 4: Gone With The Wind ----------

try:
    _winding_df = to_pandas(winding_up.select())
except Exception:
    _winding_df = pd.DataFrame()

if len(_winding_df) > 0:
    try:
        _wind_odds_df = to_pandas(wind_kalshi_odds.select())
        _winding_df = _winding_df.merge(
            _wind_odds_df[["batter_id", "kalshi_price", "market_found"]], on="batter_id", how="left",
        )
    except Exception:
        _winding_df["kalshi_price"] = None
        _winding_df["market_found"] = False

# ---- Live-ticking Kalshi odds table ----
# A genuinely live Deephaven table, not a per-refresh snapshot: a
# background thread inside the Deephaven server itself polls Kalshi every
# 30s and writes new rows via DynamicTableWriter; last_by() turns that
# growing log into an always-current 3-row table that updates in place
# (Deephaven's own cell-flash-on-update, no dashboard rebuild needed).
#
# The target player list is a mutable global re-assigned on every rebuild
# of this script, so the SAME long-lived thread (started once, ever, in
# this kernel) always tracks tonight's picks without needing to be
# stopped/restarted -- Deephaven scripts share globals across reruns in
# the same session, which is what makes this safe to leave running.
globals()["_kalshi_target_picks"] = (
    list(zip(_winding_df["batter_id"].tolist(), _winding_df["best_hr_batter"].tolist()))
    if len(_winding_df) else []
)

if "_kalshi_live_raw" not in globals():
    import threading
    import time
    import json
    import datetime
    import urllib.request
    from zoneinfo import ZoneInfo
    from deephaven import DynamicTableWriter
    import deephaven.dtypes as dht

    # The container's system clock is UTC -- writing datetime.now() straight
    # to the display column made a genuinely-ticking table look frozen 5
    # hours in the past. Stamp Central time explicitly instead.
    _CENTRAL = ZoneInfo("America/Chicago")

    _kalshi_col_defs = {
        "BatterId": dht.int64, "PlayerName": dht.string, "KalshiPrice": dht.double,
        "AmericanOdds": dht.string, "Payout10": dht.double, "LastUpdated": dht.string,
        "LastUpdatedEpoch": dht.long,
    }
    _kalshi_live_writer = DynamicTableWriter(_kalshi_col_defs)
    _kalshi_live_raw = _kalshi_live_writer.table

    def _kalshi_poll_loop():
        while True:
            try:
                targets = globals().get("_kalshi_target_picks", [])
                if targets:
                    req = urllib.request.Request(
                        "https://api.elections.kalshi.com/trade-api/v2/markets"
                        "?series_ticker=KXMLBHR&status=open&limit=1000",
                        headers={"User-Agent": "beat-the-streak-2026-dashboard"},
                    )
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        _data = json.loads(resp.read().decode())
                    _markets = _data.get("markets", [])
                    _now = datetime.datetime.now(_CENTRAL)
                    _now_str = _now.strftime("%H:%M:%S")
                    _now_epoch = int(_now.timestamp())
                    for _batter_id, _player_name in targets:
                        _target_title = f"{_player_name}: 1+ home runs?"
                        _match = next((m for m in _markets if m["title"] == _target_title), None)
                        if _match:
                            _price = float(_match["yes_ask_dollars"])
                            if _price > 0:
                                _payout = 10.0 / _price
                                _american = (
                                    f"+{round(100 * (1 - _price) / _price)}" if _price < 0.5
                                    else f"-{round(100 * _price / (1 - _price))}"
                                )
                                _kalshi_live_writer.write_row(
                                    _batter_id, _player_name, _price, _american, _payout,
                                    _now_str, _now_epoch,
                                )
            except Exception as _poll_err:
                print(f"Kalshi live poll error: {_poll_err}")
            time.sleep(30)

    threading.Thread(target=_kalshi_poll_loop, daemon=True).start()
    globals()["_kalshi_live_raw"] = _kalshi_live_raw

# now() (unlike a plain timestamp column) is a Deephaven "special" function --
# the engine re-evaluates any formula that calls it on every update cycle even
# when no new row has arrived, so Status keeps ticking live off the passage of
# time alone. A player whose game has ended stops matching a Kalshi market
# (it moves off "status=open"), so its row simply stops getting rewritten --
# without this, that reads as "broken" instead of "market closed."
kalshi_live_odds = globals()["_kalshi_live_raw"].last_by(["BatterId"]).update_view([
    "SecondsSinceUpdate = now().getEpochSecond() - LastUpdatedEpoch",
    "Status = SecondsSinceUpdate < 90 ? `LIVE` : `MARKET CLOSED`",
])
if len(_winding_df) > 0:
    _tonight_ids_str = ", ".join(str(int(x)) for x in _winding_df["batter_id"].tolist())
    kalshi_live_odds = kalshi_live_odds.where(f"BatterId in {_tonight_ids_str}")

try:
    _wind_track_df = to_pandas(wind_pick_track_record.select())
except Exception:
    _wind_track_df = None

_wind_bets = (
    _wind_track_df[_wind_track_df["bet_placed"] == True]  # noqa: E712 (pandas bool column, not a Python bool)
    if _wind_track_df is not None and len(_wind_track_df) else pd.DataFrame()
)

if len(_wind_bets) == 0:
    wind_bets_content = ui.text(
        "No settled bets yet -- Kalshi odds get logged each night and settled the next day "
        "once that night's games are final, so check back tomorrow."
    )
else:
    _wind_total_profit = _wind_bets["profit"].sum()
    _wind_bet_count = len(_wind_bets)
    _wind_win_count = int((_wind_bets["hit_hr"] == 1).sum())
    _wind_skipped = len(_wind_track_df[_wind_track_df["result"] != "Did not play"]) - _wind_bet_count

    _wind_bets_summary_text = (
        f"Simulated $10 straight bet on every pick with a Kalshi market: "
        f"{_wind_win_count} of {_wind_bet_count} won, for a total profit of ${_wind_total_profit:+.2f} "
        f"so far. {_wind_skipped} resolved pick(s) had no Kalshi market that night and are excluded "
        f"from this total (not counted as a loss)."
    )
    _wind_bets_history_df = _wind_bets.copy().sort_values("pick_date", ascending=False)
    _wind_bets_history_df["_date_label"] = pd.to_datetime(_wind_bets_history_df["pick_date"]).dt.strftime("%b %-d")

    def _wind_bet_day_line(date_label, day_df):
        parts = []
        for _, row in day_df.sort_values("rank").iterrows():
            mark = "✅" if row["hit_hr"] == 1 else "❌"
            parts.append(f"#{row['rank']} {row['best_hr_batter']} {mark} ({row['profit']:+.2f})")
        return f"{date_label}:  " + "   ".join(parts)

    wind_bets_day_list = ui.flex(
        *[
            ui.text(_wind_bet_day_line(date_label, day_df))
            for date_label, day_df in _wind_bets_history_df.groupby("_date_label", sort=False)
        ],
        direction="column",
        gap="size-50",
    )

    wind_bets_content = ui.flex(
        ui.text(_wind_bets_summary_text),
        wind_bets_day_list,
        direction="column",
        gap="size-100",
    )

_wind_resolved = (
    _wind_track_df[_wind_track_df["result"] != "Did not play"]
    if _wind_track_df is not None and len(_wind_track_df) else pd.DataFrame()
)

if len(_wind_resolved) == 0:
    wind_track_record_content = ui.text(
        "Tracking started today -- picks get scored against real results the day "
        "after they're made, so check back tomorrow to see the first results."
    )
else:
    _wind_rank1 = _wind_resolved[_wind_resolved["rank"] == 1]
    _wind_rank1_hits = int(_wind_rank1["hit_hr"].sum())
    _wind_rank1_total = len(_wind_rank1)
    _wind_overall_hits = int(_wind_resolved["hit_hr"].sum())
    _wind_overall_total = len(_wind_resolved)
    _wind_nights = _wind_resolved["pick_date"].nunique()

    _wind_summary_text = (
        f"Our #1 wind-boosted pick has gone deep in {_wind_rank1_hits} of {_wind_rank1_total} "
        f"resolved nights ({_wind_rank1_hits / _wind_rank1_total:.0%}). All 3 picks combined: "
        f"{_wind_overall_hits} of {_wind_overall_total} ({_wind_overall_hits / _wind_overall_total:.0%}) "
        f"across {_wind_nights} night(s) tracked so far. Scratched/did-not-play picks are excluded, "
        f"not counted as misses."
    )
    _wind_history_df = _wind_resolved.copy().sort_values("pick_date", ascending=False)
    _wind_history_df["_date_label"] = pd.to_datetime(_wind_history_df["pick_date"]).dt.strftime("%b %-d")

    def _wind_track_day_line(date_label, day_df):
        parts = []
        for _, row in day_df.sort_values("rank").iterrows():
            mark = "✅" if row["hit_hr"] == 1 else "❌"
            parts.append(f"#{row['rank']} {row['best_hr_batter']} {mark}")
        return f"{date_label}:  " + "   ".join(parts)

    wind_track_record_day_list = ui.flex(
        *[
            ui.text(_wind_track_day_line(date_label, day_df))
            for date_label, day_df in _wind_history_df.groupby("_date_label", sort=False)
        ],
        direction="column",
        gap="size-50",
    )

    wind_track_record_content = ui.flex(
        ui.text(_wind_summary_text),
        wind_track_record_day_list,
        direction="column",
        gap="size-100",
    )

if NO_GAMES_TODAY:
    winding_up_content = ui.flex(
        ui.heading("NO GAMES TODAY"),
        ui.text("MLB has no games scheduled today (All-Star break/off day) -- no ballparks to check wind for."),
        direction="column", gap="size-100",
    )
elif len(_winding_df) == 0:
    winding_up_content = ui.text(
        "No parks with wind blowing out tonight -- or lineups aren't posted yet "
        "to identify the best power-hitting matchup. Check back later."
    )
else:
    _WIND_ACCENTS = [DH_PINK, DH_CYAN, DH_BLUE]

    def _american_odds(implied_prob):
        # Kalshi prices are cents-on-the-dollar (== implied probability for
        # a fairly priced contract) -- convert to the familiar sportsbook
        # +/-XXX format instead of a raw percentage.
        if implied_prob <= 0 or implied_prob >= 1:
            return None
        if implied_prob < 0.5:
            return f"+{round(100 * (1 - implied_prob) / implied_prob)}"
        return f"-{round(100 * implied_prob / (1 - implied_prob))}"

    def _wind_card(row):
        rank = int(row["rank"])
        accent = _WIND_ACCENTS[(rank - 1) % len(_WIND_ACCENTS)]

        why_stats = [ui.text(f"{int(row['hr'])} home runs this season ({row['hr_rate']:.1%} of at-bats)")]
        if pd.notna(row.get("ba")) and pd.notna(row.get("xba")):
            why_stats.append(ui.text(f"Batting average: {row['ba']:.3f} (expected: {row['xba']:.3f})"))
        if pd.notna(row.get("hard_hit_pct")):
            why_stats.append(ui.text(f"Hard-hit rate: {row['hard_hit_pct']:.1%}"))
        if pd.notna(row.get("sweet_spot_pct")):
            why_stats.append(ui.text(f"Sweet-spot rate: {row['sweet_spot_pct']:.1%}"))

        if row.get("market_found"):
            price = row["kalshi_price"]
            payout = 10.0 / price
            american = _american_odds(price)
            odds_line = ui.text(
                f"Kalshi: {american} -- $10 bet pays ${payout:.2f}",
                UNSAFE_style={"fontWeight": "bold", "color": accent},
            )
        else:
            odds_line = ui.text("No live Kalshi market for this player tonight")

        return ui.flex(
            ui.heading(row["park_name"]),
            ui.text(f"{row['team']} vs {row['opponent']}"),
            ui.flex(
                ui.text(
                    f"{row['wind_speed_mph']:.0f} mph blowing OUT",
                    UNSAFE_style={"fontWeight": "bold", "color": accent, "fontSize": "2em"},
                ),
                ui.text(f"({row['wind_from']})", UNSAFE_style={"fontSize": "2em"}),
                direction="row", wrap=True, gap="size-50", align_items="baseline",
                flex_grow=0,
            ),
            ui.text(f"#{rank}: {row['best_hr_batter']}"),
            odds_line,
            ui.dialog_trigger(
                ui.action_button("Here's why"),
                ui.dialog(
                    ui.heading(f"{row['best_hr_batter']} -- home run profile"),
                    ui.content(ui.flex(*why_stats, direction="column", gap="size-100")),
                ),
                type="modal",
            ),
            direction="column",
            gap="size-75",
            flex_grow=1,
            flex_basis=0,
            UNSAFE_style={
                "borderLeft": f"4px solid {accent}",
                "backgroundColor": "rgba(255, 255, 255, 0.03)",
                "borderRadius": "6px",
                "padding": "12px 16px",
            },
        )

    wind_cards = ui.flex(
        *[_wind_card(row) for _, row in _winding_df.iterrows()],
        direction="row", gap="size-200", wrap=True,
    )

    kalshi_live_box = ui.flex(
        ui.heading("LIVE Kalshi Odds"),
        ui.text(
            "Ticking straight from Deephaven's engine -- a background thread in the "
            "Deephaven server polls Kalshi every 30 seconds and writes new rows into "
            "a live table; last_by() keeps it collapsed to each player's latest price. "
            "LastUpdated is Central time. Status flips to MARKET CLOSED on its own, "
            "with no new data written, once a player's game ends and Kalshi closes "
            "that market -- Deephaven recomputes it every cycle just from the clock."
        ),
        ui.table(kalshi_live_odds, show_search=False, density="compact"),
        direction="column", gap="size-100",
    )

    winding_up_hr_chart = dx.bar(
        winding_up.select(), x="best_hr_batter", y="hr",
        title="Season home runs -- tonight's wind-boosted power threats",
        color="hr_rate", color_continuous_scale=DH_CYAN_SCALE,
        unsafe_update_figure=_style_generic_bar_chart,
    )

    winding_up_content = ui.flex(
        ui.heading("TONIGHTS TOP 3 BALLPARKS WITH WIND BLOWING OUT"),
        wind_cards,
        kalshi_live_box,
        ui.flex(winding_up_hr_chart, flex_grow=0, height="440px"),
        ui.heading("Wind Pick Track Record"),
        wind_track_record_content,
        ui.heading("Simulated $10 Bets (live Kalshi odds)"),
        wind_bets_content,
        direction="column",
        gap="size-200",
        height="100%",
    )

winding_up_box = ui.panel(
    winding_up_content,
    title="Gone With The Wind",
)

# ---------- Last updated ----------

_last_updated_df = to_pandas(last_updated.select())
_last_updated_str = _last_updated_df["last_updated"][0]
last_updated_box = ui.panel(
    ui.flex(
        ui.text(f"Last updated: {_last_updated_str}  (run daily_refresh.py to refresh)"),
        ui.flex(
            ui.flex(width="10px", height="10px", UNSAFE_style={"backgroundColor": DH_BLUE}),
            ui.flex(width="10px", height="10px", UNSAFE_style={"backgroundColor": DH_CYAN}),
            ui.flex(width="10px", height="10px", UNSAFE_style={"backgroundColor": DH_GOLD}),
            ui.flex(width="10px", height="10px", UNSAFE_style={"backgroundColor": DH_PINK}),
            ui.text("Powered by Deephaven"),
            direction="row", gap="size-50", align_items="center",
        ),
        direction="row", justify_content="space-between", align_items="center", width="100%",
    ),
)

# ---------- Assemble (tabbed) ----------

# ui.row/ui.column are golden-layout's own panel-docking primitives --
# using them to group several sections under ONE tab (row/column of
# panels, with no wrapping panel) throws "ui.panel must be a top-level
# component" at render time even though it parses fine server-side. The
# working pattern (confirmed): each tab is exactly ONE real panel, and
# ui.grid (a plain CSS grid, unrelated to golden-layout) arranges the
# sections' content inside that single panel.
tonights_picks_tab = ui.panel(
    ui.grid(
        top5_box, leaderboard_box,
        season_trend_box, worst5_box,
        columns=["1fr", "1fr"],
        rows=["1fr", "1fr"],
        gap="size-200",
        height="100%",
    ),
    title="Tonight's Picks",
)

model_history_tab = ui.panel(
    ui.grid(
        track_record_box, backfit_box,
        columns=["30%", "70%"],
        gap="size-200",
        height="100%",
    ),
    title="Model History",
)

bts_dashboard = ui.dashboard(
    ui.column(
        ui.row(last_updated_box, height=1),
        ui.stack(tonights_picks_tab, model_history_tab, hindsight_box, winding_up_box, height=11),
    )
)
"""


def main():
    no_games_today = len(pd.read_csv("data/todays_probable_pitchers.csv")) == 0
    script = DH_SCRIPT.replace("__NO_GAMES_TODAY__", str(no_games_today))

    session = Session(
        host="localhost",
        port=10000,
        auth_type="io.deephaven.authentication.psk.PskAuthenticationHandler",
        auth_token="deephaven123",
    )
    session.run_script(script)
    print("Created bts_dashboard in Deephaven.")
    session.close()


if __name__ == "__main__":
    main()

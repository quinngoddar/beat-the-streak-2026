# Beat the Streak 2026

A live analytics dashboard for MLB's [Beat the Streak](https://www.mlb.com/apps/beat-the-streak) contest, built on [Deephaven](https://deephaven.io/), covering the 2026 season.

## What's on the dashboard

- **Top 5 Hit Picks Tonight** — best hitters in tonight's confirmed (or predicted, clearly tagged) lineups, ranked by a composite score blending trailing 10-game form with Baseball Savant matchup and quality-of-contact metrics (xBA, BACON/xBACON, strikeout rate, hard-hit%, day/night and platoon splits). Each pick comes with a plain-language "why" explanation and a flag for correlated risk (multiple picks facing the same pitcher).
- **Worst 5 Pitchers Tonight** — tonight's probable starters allowing the highest opponent PAA, with a pitch-mix profile note for each.
- **Track Record** — every past pick scored against what actually happened, so the model's real accuracy is visible, wins and losses alike.
- **Hindsight 20/20** — a real-world exercise: over the last 29 days, which pair of the most jersey-popular players (both needing a hit, the actual Beat the Streak rule) would have kept a streak alive every single day — 58 correct picks in a row, clearing the real Beat the Streak requirement of 57 consecutive correct picks to win.
- **Season BA Leaders** — pulled straight from MLB's own official leaderboard (same source ESPN/MLB.com use, so rank and BA always match the real thing), with our own PAA metric attached on top.
- **Who's Hot** — leaderboard of hitters most above their own season average over their last 10 games.
- **Backfit Streak** — a simulated season-long streak using the same composite-score criteria as the live Top 5 picks (trailing 10-game form + Baseball Savant quality-of-contact metrics), replayed day by day with no lookahead. Explicitly a retroactive "what would have worked" exercise, not a forward prediction.
- **Winding Up** — tonight's top 3 ballparks with wind blowing out, paired with the best home-run hitter in that specific matchup.

Every section with a long explanation collapses it behind a "What does this show?" button, so the dashboard reads clean at a glance with detail one click away.

On a true league-wide off day (All-Star break, etc.), the lineup-dependent sections (Top 5, Worst 5, Winding Up) show a clear "NO GAMES TODAY" message instead of stale or empty data.

## Background

This project follows Deephaven's own 2022 "Beat the Streak" blog series:
- [The setup](https://deephaven.io/blog/2022/06/21/deephaven-mlb-bts/)
- [Can a Village Beat DiMaggio's Streak?](https://deephaven.io/blog/2022/06/23/mlb-analytics/)
- [Analyzing MLB hits 101](https://deephaven.io/blog/2022/07/02/bts-basic-analysis/)
- [MLB, Real-time Data, and At-Bats](https://deephaven.io/blog/2022/10/07/bts-prototype/)

And borrows its backtesting approach from [ryan112358/beat-the-streak](https://github.com/ryan112358/beat-the-streak). Batter/pitcher data comes from [pybaseball](https://github.com/jldbc/pybaseball) (Statcast/Baseball Savant) and the MLB Stats API; jersey-popularity data is a manually curated top-20 list; ballpark wind conditions come from [covers.com](https://www.covers.com/sport/mlb/weather).

## Setup

```
python3.11 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

Requires a running Deephaven Community Core server (see [deephaven.io](https://deephaven.io/) for Docker instructions).

## Running it

```
./.venv/bin/python3 scripts/daily_refresh.py
```

This re-pulls every data source, rebuilds every section, and rebuilds the `bts_dashboard` panel in Deephaven, in dependency order. Refresh is currently manual, run it whenever you want the dashboard to reflect the latest games and lineups. Close and reopen the `bts_dashboard` tab in the Deephaven IDE afterward to see the update.

To just re-check tonight's lineups for late scratches without a full refresh (useful closer to game time):

```
./.venv/bin/python3 scripts/refresh_and_check_scratches.py
./.venv/bin/python3 scripts/log_daily_picks.py
```

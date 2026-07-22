"""
One-command daily refresh: reruns the entire pipeline in dependency order,
loads every result into Deephaven, stamps a last-updated timestamp, and
rebuilds the live dashboard. Run this once a day (or any time you want to
make sure everything reflects the latest games/lineups) instead of running
each step by hand.
"""
import subprocess
import sys
from datetime import datetime

import pandas as pd

VENV_PY = sys.executable

# Originally assumed top5_tonight/worst5_pitchers_tonight would "almost
# never" come back empty (predicted-lineup fallback covers most gaps), so
# they were exempted from the empty-table skip below -- turns out a true
# league-wide off day (All-Star break, etc.) produces zero games at all,
# hitting the exact 0-row hang this skip logic exists to avoid. No table
# is exempt now; build_full_dashboard.py handles all of these being
# missing/unbound gracefully.
ALWAYS_LOAD = set()

PIPELINE_STEPS = [
    "fetch_team_abbreviations.py",
    "fetch_2026_batting_logs.py",
    "fetch_official_ba_leaders.py",
    "fetch_pitcher_season_stats.py",
    "fetch_hr_rate_stats.py",
    "fetch_game_daynight.py",
    "fetch_savant_splits.py",
    "fetch_advanced_metrics.py",
    "backfit_model.py",
    "build_leaderboard.py",
    "fetch_jersey_popularity.py",
    "hindsight_2020.py",
    "build_predicted_lineups.py",
    "refresh_and_check_scratches.py",
    "build_matchup_reasoning.py",
    "log_daily_picks.py",
    "score_pick_history.py",
    "fetch_wind_data.py",
    "build_winding_up.py",
    "fetch_kalshi_hr_odds.py",
    "log_wind_picks.py",
    "score_wind_pick_history.py",
]

LOAD_STEPS = [
    ("data/batting_game_logs_2026.csv", "batting_game_logs_2026"),
    ("data/official_ba_leaders_2026.csv", "official_ba_leaders_2026"),
    ("data/backfit_daily_picks_2026.csv", "backfit_daily_picks_2026"),
    ("data/backfit_top_streaks.csv", "backfit_top_streaks"),
    ("data/current_leaderboard_2026.csv", "current_leaderboard_2026"),
    ("data/hindsight_2020_26d.csv", "hindsight_2020_26d"),
    ("data/hindsight_regulars_2026.csv", "hindsight_regulars_2026"),
    ("data/jersey_popularity_pool.csv", "jersey_popularity_pool"),
    ("data/top5_tonight.csv", "top5_tonight"),
    ("data/worst5_pitchers_tonight.csv", "worst5_pitchers_tonight"),
    ("data/scratch_log.csv", "scratch_log"),
    ("data/pick_track_record.csv", "pick_track_record"),
    ("data/hr_rate_stats_2026.csv", "hr_rate_stats_2026"),
    ("data/winding_up.csv", "winding_up"),
    ("data/wind_kalshi_odds.csv", "wind_kalshi_odds"),
    ("data/wind_pick_track_record.csv", "wind_pick_track_record"),
    ("data/batter_savant_splits_2026.csv", "batter_savant_splits_2026"),
    ("data/pitcher_profiles_2026.csv", "pitcher_profiles_2026"),
    ("data/advanced_batter_metrics_2026.csv", "advanced_batter_metrics_2026"),
]


def run(script: str):
    print(f"\n{'=' * 60}\nRunning {script}\n{'=' * 60}")
    subprocess.run([VENV_PY, f"scripts/{script}"], check=True)


def main():
    for script in PIPELINE_STEPS:
        run(script)

    print(f"\n{'=' * 60}\nLoading everything into Deephaven\n{'=' * 60}")
    for csv_path, table_name in LOAD_STEPS:
        # A 0-data-row CSV (e.g. "no lineup changes today") has been observed
        # to hang Deephaven's Flight import indefinitely, even after fixing
        # the Arrow null-type issue that seemed related -- the exact cause is
        # still unclear, so rather than risk hanging the whole daily refresh,
        # skip loading tables with nothing in them. Downstream dashboard code
        # already handles a missing/unbound table gracefully.
        if table_name not in ALWAYS_LOAD and sum(1 for _ in open(csv_path)) <= 1:
            print(f"Skipping {table_name} -- {csv_path} has no data rows.")
            continue
        subprocess.run([VENV_PY, "scripts/load_into_deephaven.py", csv_path, table_name], check=True)

    now = datetime.now()
    pd.DataFrame([{"last_updated": now.strftime("%Y-%m-%d %I:%M %p")}]).to_csv(
        "data/last_updated.csv", index=False
    )
    subprocess.run(
        [VENV_PY, "scripts/load_into_deephaven.py", "data/last_updated.csv", "last_updated"], check=True
    )

    print(f"\n{'=' * 60}\nRunning compute_metrics.py (needs batting_game_logs_2026 already loaded)\n{'=' * 60}")
    run("compute_metrics.py")

    print(f"\n{'=' * 60}\nRebuilding dashboard\n{'=' * 60}")
    run("build_full_dashboard.py")

    print(f"\nDaily refresh complete at {now.strftime('%Y-%m-%d %I:%M %p')}.")
    print("Close any existing bts_dashboard tab in Deephaven and reopen it to see the refreshed data.")


if __name__ == "__main__":
    main()

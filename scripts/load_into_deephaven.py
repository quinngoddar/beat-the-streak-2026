"""Load a local CSV into the running Deephaven session as a live table.

Usage: load_into_deephaven.py <csv_path> <table_name>
"""
import subprocess
import sys
import time

import pandas as pd
import pyarrow as pa
from pydeephaven import Session

DH_HOST_KWARGS = dict(
    host="localhost",
    port=10000,
    auth_type="io.deephaven.authentication.psk.PskAuthenticationHandler",
    auth_token="deephaven123",
)

MAX_ATTEMPTS = 3
DOCKER_CONTAINER = "deephaven"
CONTAINER_DATA_DIR = "/data"


def _build_arrow_table(csv_path: str) -> pa.Table:
    date_cols = [c for c in ["game_date", "stats_as_of", "start_date", "end_date", "pick_date"]
                 if c in pd.read_csv(csv_path, nrows=0).columns]
    df = pd.read_csv(csv_path, parse_dates=date_cols)
    arrow_table = pa.Table.from_pandas(df, preserve_index=False)

    # pydeephaven doesn't support arrow's large_string/large_binary; downcast to string.
    # Replace only the affected column in place with set_column, rather than
    # Table.cast()-ing the whole table against a rebuilt schema: casting the
    # full table silently corrupted every column whose Field object was passed
    # through unchanged, leaving only the rebuilt (large_string->string) column
    # intact after the round-trip through Deephaven's Flight import.
    # A 0-row CSV (e.g. "no changes today") can't have its column types
    # inferred by pandas, so every column comes through as Arrow's untyped
    # `null` type -- which appears to hang Deephaven's Flight import
    # entirely (not just render wrong, actually hang). Give those columns a
    # concrete type too, same set_column-in-place approach as large_string.
    for i, field in enumerate(arrow_table.schema):
        if field.type == pa.large_string():
            new_field = field.with_type(pa.string())
            arrow_table = arrow_table.set_column(i, new_field, arrow_table.column(i).cast(pa.string()))
        elif field.type == pa.null():
            new_field = field.with_type(pa.string())
            arrow_table = arrow_table.set_column(i, new_field, arrow_table.column(i).cast(pa.string()))

    return arrow_table


def _fallback_native_read_csv(csv_path: str, table_name: str, expected_rows: int) -> bool:
    """Last resort when the Arrow Flight import path won't reliably bind a
    table: import_table()+bind_table() can report success (the just-created
    table object even reports the right size) while the name never becomes
    reliably resolvable via open_table -- reproduced even within the same
    session immediately after bind_table, and even on a freshly restarted
    server with no other client activity, for reasons never root-caused.
    Deephaven's own server-side CSV reader has proven reliable for the exact
    same files, so copy the CSV into the container's mounted volume and read
    it natively instead. Trade-off: columns land as plain strings here
    (Deephaven's read_csv doesn't infer date-string columns as timestamps
    the way our pandas parse_dates step does), so this is a fallback for
    when the primary path fails, not the default -- fine for the tables
    this has actually been needed for, none of which chart or sort on a
    date column from here."""
    container_path = f"{CONTAINER_DATA_DIR}/{table_name}.csv"
    subprocess.run(
        ["docker", "cp", csv_path, f"{DOCKER_CONTAINER}:{container_path}"], check=True
    )

    session = Session(**DH_HOST_KWARGS)
    session.run_script(
        f'from deephaven import read_csv\n{table_name} = read_csv("{container_path}")\n'
    )
    session.close()

    verify_session = Session(**DH_HOST_KWARGS)
    try:
        bound = verify_session.open_table(table_name)
        ok = bound.size == expected_rows
    except Exception:
        ok = False
    verify_session.close()
    return ok


def main():
    if len(sys.argv) == 3:
        csv_path, table_name = sys.argv[1], sys.argv[2]
    else:
        csv_path, table_name = "data/batting_game_logs_2026.csv", "batting_game_logs_2026"

    arrow_table = _build_arrow_table(csv_path)
    expected_rows = arrow_table.num_rows

    # Binding has been observed to silently "succeed" (the just-created table
    # object reports the right size) while the name never becomes reliably
    # resolvable via open_table -- reproduced even within the same session,
    # right after bind_table, and even on a freshly restarted server, so it
    # isn't tied to server uptime or any content pattern found so far. Rather
    # than trust a successful-looking bind, verify it from a SEPARATE session
    # (matching how every downstream script actually consumes these tables)
    # and retry if it didn't take.
    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        session = Session(**DH_HOST_KWARGS)
        dh_table = session.import_table(arrow_table)
        session.bind_table(table_name, dh_table)
        session.close()

        verify_session = Session(**DH_HOST_KWARGS)
        try:
            bound = verify_session.open_table(table_name)
            if bound.size == expected_rows:
                print(f"Bound '{table_name}' in Deephaven with {bound.size} rows.")
                verify_session.close()
                return
            last_error = f"row count mismatch: expected {expected_rows}, got {bound.size}"
        except Exception as e:
            last_error = str(e)
        verify_session.close()

        print(
            f"Warning: '{table_name}' failed verification on attempt {attempt}/{MAX_ATTEMPTS} "
            f"({last_error}) -- retrying.",
            file=sys.stderr,
        )
        time.sleep(1)

    print(
        f"'{table_name}' didn't bind reliably via Arrow Flight after {MAX_ATTEMPTS} attempts "
        f"({last_error}) -- falling back to Deephaven's native CSV reader.",
        file=sys.stderr,
    )
    if _fallback_native_read_csv(csv_path, table_name, expected_rows):
        print(f"Bound '{table_name}' in Deephaven with {expected_rows} rows (native read_csv fallback).")
        return

    raise RuntimeError(
        f"Failed to reliably bind '{table_name}' after {MAX_ATTEMPTS} Arrow Flight attempts "
        f"and a native read_csv fallback: {last_error}"
    )


if __name__ == "__main__":
    main()

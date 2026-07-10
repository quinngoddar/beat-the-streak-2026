"""Load a local CSV into the running Deephaven session as a live table.

Usage: load_into_deephaven.py <csv_path> <table_name>
"""
import sys

import pandas as pd
import pyarrow as pa
from pydeephaven import Session


def main():
    if len(sys.argv) == 3:
        csv_path, table_name = sys.argv[1], sys.argv[2]
    else:
        csv_path, table_name = "data/batting_game_logs_2026.csv", "batting_game_logs_2026"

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

    session = Session(
        host="localhost",
        port=10000,
        auth_type="io.deephaven.authentication.psk.PskAuthenticationHandler",
        auth_token="deephaven123",
    )
    dh_table = session.import_table(arrow_table)
    session.bind_table(table_name, dh_table)
    print(f"Bound '{table_name}' in Deephaven with {dh_table.size} rows.")
    session.close()


if __name__ == "__main__":
    main()

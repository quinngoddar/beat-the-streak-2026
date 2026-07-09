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

    df = pd.read_csv(csv_path, parse_dates=["game_date"])
    arrow_table = pa.Table.from_pandas(df, preserve_index=False)

    # pydeephaven doesn't support arrow's large_string/large_binary; downcast to string.
    new_fields = []
    for field in arrow_table.schema:
        if field.type == pa.large_string():
            new_fields.append(field.with_type(pa.string()))
        else:
            new_fields.append(field)
    arrow_table = arrow_table.cast(pa.schema(new_fields))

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

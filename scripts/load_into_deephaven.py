"""Load the local 2026 batting game log CSV into the running Deephaven session as a live table."""
import pandas as pd
import pyarrow as pa
from pydeephaven import Session

CSV_PATH = "data/batting_game_logs_2026.csv"
TABLE_NAME = "batting_game_logs_2026"


def main():
    df = pd.read_csv(CSV_PATH, parse_dates=["game_date"])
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
    session.bind_table(TABLE_NAME, dh_table)
    print(f"Bound '{TABLE_NAME}' in Deephaven with {dh_table.size} rows.")

    result = session.run_script(f"print({TABLE_NAME}.size)")
    session.close()


if __name__ == "__main__":
    main()

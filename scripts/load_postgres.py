"""Loads every data/marts/*.parquet into Postgres schema `marts` (replaced on each run)."""

import io
import os
from pathlib import Path

import pandas as pd
import psycopg2

MARTS = Path(__file__).resolve().parents[1] / "data" / "marts"
PG_TYPES = {"int64": "bigint", "Int64": "bigint", "float64": "double precision", "bool": "boolean",
            "datetime64[ns]": "timestamp", "datetime64[us]": "timestamp", "object": "text", "string": "text"}


def main():
    conn = psycopg2.connect(host=os.getenv("PG_HOST", "localhost"), port=int(os.getenv("PG_PORT", "5433")),
                            dbname=os.getenv("PG_DB", "experiments"), user=os.getenv("PG_USER", "analytics"),
                            password=os.getenv("PG_PASSWORD", "analytics"))
    with conn, conn.cursor() as cur:
        cur.execute("create schema if not exists marts")
        for path in sorted(MARTS.glob("*.parquet")):
            df = pd.read_parquet(path)
            for c in df.columns:
                if isinstance(df[c].dtype, pd.PeriodDtype):
                    df[c] = df[c].astype(str)
            cols = ", ".join(f'"{c}" {PG_TYPES.get(str(t), "text")}' for c, t in df.dtypes.items())
            cur.execute(f'drop table if exists marts."{path.stem}"')
            cur.execute(f'create table marts."{path.stem}" ({cols})')
            buf = io.StringIO()
            df.to_csv(buf, index=False, header=False, na_rep="\\N")
            buf.seek(0)
            cur.copy_expert(f'copy marts."{path.stem}" from stdin with (format csv, null \'\\N\')', buf)
            print(f"marts.{path.stem}: {len(df):,} rows")
    conn.close()


if __name__ == "__main__":
    main()

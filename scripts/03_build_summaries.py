#!/usr/bin/env python3
import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd


def get_tables(conn):
    q = "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    return [r[0] for r in conn.execute(q).fetchall()]


def get_columns(conn, table_name: str):
    q = f'PRAGMA table_info("{table_name}")'
    return [r[1] for r in conn.execute(q).fetchall()]


def build_region_summary(conn, table_name: str):
    cols = get_columns(conn, table_name)
    if "REGION" not in cols:
        return pd.DataFrame()

    has_factor = "FACTOR_PRODUCTOR" in cols
    factor_expr = (
        'SUM(CASE WHEN TRIM(COALESCE(FACTOR_PRODUCTOR, "")) = "" THEN 0 ELSE CAST(FACTOR_PRODUCTOR AS REAL) END)'
        if has_factor
        else "NULL"
    )
    q = f'''
        SELECT
            REGION,
            COUNT(*) AS row_count,
            {factor_expr} AS factor_productor_sum
        FROM "{table_name}"
        GROUP BY REGION
        ORDER BY REGION
    '''
    df = pd.read_sql_query(q, conn)
    df.insert(0, "table", table_name)
    return df


def main():
    parser = argparse.ArgumentParser(description="Build ENA summary outputs from SQLite")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--sqlite-path", type=Path, default=None)
    args = parser.parse_args()

    project_root = args.project_root
    sqlite_path = args.sqlite_path or (project_root / "outputs/01_ena_2023.sqlite")
    row_counts_path = project_root / "outputs/02_table_row_counts.csv"

    if not sqlite_path.exists():
        raise FileNotFoundError(f"Missing SQLite file: {sqlite_path}. Run 02_load_csvs_to_sqlite.py first.")

    conn = sqlite3.connect(sqlite_path)
    try:
        tables = get_tables(conn)
        summary_frames = [build_region_summary(conn, t) for t in tables]
        summary_frames = [df for df in summary_frames if not df.empty]

        if summary_frames:
            summary = pd.concat(summary_frames, ignore_index=True)
        else:
            summary = pd.DataFrame(columns=["table", "REGION", "row_count", "factor_productor_sum"])

        summary.to_csv(project_root / "outputs/03_summary_by_region.csv", index=False, encoding="utf-8")

        if row_counts_path.exists():
            row_counts = pd.read_csv(row_counts_path)
            total_rows = int(row_counts["rows"].sum())
        else:
            total_rows = None

        overview = {
            "sqlite": str(sqlite_path.relative_to(project_root)).replace("\\", "/"),
            "table_count": len(tables),
            "tables_with_region": int(summary["table"].nunique()) if not summary.empty else 0,
            "total_rows": total_rows,
        }
        (project_root / "outputs/03_data_overview.json").write_text(
            json.dumps(overview, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        if not summary.empty:
            top = (
                summary.groupby("REGION", as_index=False)["row_count"]
                .sum()
                .sort_values("row_count", ascending=False)
            )
            top.to_csv(project_root / "outputs/03_region_totals.csv", index=False, encoding="utf-8")
    finally:
        conn.close()

    print("Summary outputs generated.")


if __name__ == "__main__":
    main()

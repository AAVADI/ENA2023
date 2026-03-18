#!/usr/bin/env python3
import argparse
import json
import re
import sqlite3
from pathlib import Path

import pandas as pd


def sanitize_identifier(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    if not text:
        text = "table"
    if text[0].isdigit():
        text = f"t_{text}"
    return text


def detect_encoding(csv_path: Path) -> str:
    encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]
    for enc in encodings:
        try:
            with csv_path.open("r", encoding=enc) as f:
                f.readline()
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"


def first_non_empty(series: pd.Series) -> str:
    for v in series:
        if pd.notna(v):
            s = str(v).strip()
            if s:
                return s
    return ""


def load_csv_to_sqlite(conn, csv_path: Path, table_name: str):
    encoding = detect_encoding(csv_path)
    row_count = 0
    first_chunk = True
    columns = []
    samples = {}

    reader = pd.read_csv(
        csv_path,
        dtype="string",
        encoding=encoding,
        keep_default_na=False,
        na_filter=False,
        chunksize=50000,
    )

    for chunk in reader:
        if first_chunk:
            columns = list(chunk.columns)
            for col in columns:
                samples[col] = first_non_empty(chunk[col])

        chunk.to_sql(table_name, conn, if_exists="replace" if first_chunk else "append", index=False)
        row_count += len(chunk)
        first_chunk = False

    return {
        "table": table_name,
        "source_csv": str(csv_path).replace("\\", "/"),
        "rows": row_count,
        "columns": columns,
        "samples": samples,
        "encoding": encoding,
    }


def main():
    parser = argparse.ArgumentParser(description="Load extracted ENA CSV files into SQLite")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--sqlite-path", type=Path, default=None)
    args = parser.parse_args()

    project_root = args.project_root
    extracted_root = project_root / "inputs/extracted_modules"
    sqlite_path = args.sqlite_path or (project_root / "outputs/01_ena_2023.sqlite")

    csv_files = sorted(extracted_root.rglob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found under {extracted_root}. Run 01_extract_ena_2023.py first.")

    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    if sqlite_path.exists():
        sqlite_path.unlink()

    row_reports = []
    col_reports = []
    table_catalog = []

    conn = sqlite3.connect(sqlite_path)
    try:
        for csv_path in csv_files:
            rel_parts = csv_path.relative_to(extracted_root).parts
            module = sanitize_identifier(rel_parts[0]) if rel_parts else "module"
            stem = sanitize_identifier(csv_path.stem)
            table_name = f"{module}__{stem}"

            result = load_csv_to_sqlite(conn, csv_path, table_name)
            row_reports.append({
                "table": table_name,
                "rows": result["rows"],
                "encoding": result["encoding"],
                "source_csv": str(csv_path.relative_to(project_root)).replace("\\", "/"),
            })
            table_catalog.append({
                "table": table_name,
                "module": module,
                "source_csv": str(csv_path.relative_to(project_root)).replace("\\", "/"),
            })

            for idx, col in enumerate(result["columns"], start=1):
                col_reports.append({
                    "table": table_name,
                    "column_position": idx,
                    "column_name": col,
                    "sample_value": result["samples"].get(col, ""),
                })

        pd.DataFrame(row_reports).to_csv(project_root / "outputs/02_table_row_counts.csv", index=False, encoding="utf-8")
        pd.DataFrame(col_reports).to_csv(project_root / "outputs/02_table_columns.csv", index=False, encoding="utf-8")
        pd.DataFrame(table_catalog).to_csv(project_root / "reports/02_table_catalog.csv", index=False, encoding="utf-8")

        overview = {
            "sqlite_path": str(sqlite_path.relative_to(project_root)).replace("\\", "/"),
            "table_count": len(row_reports),
            "total_rows": int(sum(r["rows"] for r in row_reports)),
        }
        (project_root / "reports/02_sqlite_overview.json").write_text(
            json.dumps(overview, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    finally:
        conn.close()

    print(f"Loaded {len(row_reports)} CSV tables into {sqlite_path.name}.")


if __name__ == "__main__":
    main()

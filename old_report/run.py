#!/usr/bin/env python3
"""Run the old denial report on the claim files, the way it always ran: by hand, once a month.

    python3 old_report/run.py 2026-10     every file up to October 2026

It puts the files into a SQLite database in memory, runs denial_report.sql and saves the
result as a CSV file beside the claim files, where the new pipeline can pick it up.
"""

from __future__ import annotations

import csv
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
HEADER = ["month", "payer", "denial_code", "denied_claims", "denied_amount"]


def load(database: sqlite3.Connection, table: str, path: Path) -> None:
    """Add a CSV file to a table, every column as text."""
    with path.open(newline="") as file:
        rows = csv.reader(file)
        columns = next(rows)
        database.execute(f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(columns)})")
        marks = ", ".join("?" for _ in columns)
        database.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)


def run(claims: list[Path], payers: Path) -> list[tuple]:
    database = sqlite3.connect(":memory:")
    try:
        load(database, "payers", payers)
        for path in claims:
            load(database, "claims", path)
        return database.execute((HERE / "denial_report.sql").read_text()).fetchall()
    finally:
        database.close()


def main(through: str) -> None:
    found = {p.stem[-7:]: p for p in DATA.glob("*/claims/claims_*.csv")}
    if through not in found:
        raise SystemExit(f"No file for {through!r}. There are files for: {', '.join(sorted(found))}")
    claims = [path for month, path in sorted(found.items()) if month <= through]
    rows = run(claims, DATA / "landing" / "reference" / "payers.csv")

    out = found[through].parents[1] / "old_report" / f"denials_through_{through}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows([*row[:4], f"{row[4]:.2f}"] for row in rows)
    print(
        f"{len(claims)} files, {sum(r[3] for r in rows):,} denied claims, "
        f"${sum(r[4] for r in rows):,.2f}. Saved as {out.relative_to(HERE.parent)}"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])

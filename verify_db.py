#!/usr/bin/env python3
"""
verify_db.py
------------
Independent command-line tool to inspect the bookkeeping SQLite database.

Examples:

    python verify_db.py --db ./database/bookkeeping.sqlite3 --summary
    python verify_db.py --db ./database/bookkeeping.sqlite3 --count
    python verify_db.py --db ./database/bookkeeping.sqlite3 --list 2024
    python verify_db.py --db ./database/bookkeeping.sqlite3 --head 20

No imports from your bookkeeping package — fully standalone.
"""

import argparse
import sqlite3
from pathlib import Path
from textwrap import shorten


def open_db(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise FileNotFoundError(f"Database file does not exist: {path}")
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


# -------------------------------------------------------------------------
def cmd_count(conn: sqlite3.Connection) -> None:
    cur = conn.execute("SELECT COUNT(*) AS n FROM transactions;")
    row = cur.fetchone()
    print(f"\nTotal transactions in DB: {row['n']}\n")


# -------------------------------------------------------------------------
def cmd_summary(conn: sqlite3.Connection) -> None:
    print("\n=== Summary by Year ===\n")
    cur = conn.execute("""
        SELECT year,
               COUNT(*) AS n,
               SUM(CASE WHEN type='inflow' THEN value ELSE 0 END) AS inflow,
               SUM(CASE WHEN type='outflow' THEN value ELSE 0 END) AS outflow
        FROM transactions
        GROUP BY year
        ORDER BY year;
    """)

    rows = cur.fetchall()
    if not rows:
        print("No rows found.")
        return

    for r in rows:
        inflow = r['inflow'] or 0
        outflow = r['outflow'] or 0
        net = inflow - outflow
        print(f"Year {r['year']}: {r['n']} txns | +{inflow:.2f} / -{outflow:.2f} | Net {net:.2f}")
    print()


# -------------------------------------------------------------------------
def cmd_list_year(conn: sqlite3.Connection, year: int) -> None:
    print(f"\n=== Transactions for {year} ===\n")
    cur = conn.execute("""
        SELECT *
        FROM transactions
        WHERE year = ?
        ORDER BY year, month, day, id;
    """, (year,))
    rows = cur.fetchall()

    if not rows:
        print("No transactions found.\n")
        return

    for r in rows:
        desc = shorten(r["description"] or "", width=40, placeholder="…")
        raw = shorten(r["raw_description"] or "", width=40, placeholder="…")
        print(f"{r['date']:>12} | {desc:<40} | {raw:<40} | {r['value']:.2f} | {r['type']}")
    print()


# -------------------------------------------------------------------------
def cmd_head(conn: sqlite3.Connection, n: int) -> None:
    print(f"\n=== First {n} rows in DB ===\n")
    cur = conn.execute("""
        SELECT *
        FROM transactions
        ORDER BY id ASC
        LIMIT ?;
    """, (n,))
    rows = cur.fetchall()

    if not rows:
        print("No rows found.\n")
        return

    for r in rows:
        desc = shorten(r["description"] or "", width=40)
        print(f"[{r['id']:>6}] {r['date']:>12} | {desc:<40} | {r['value']:.2f} | {r['type']}")
    print()


# -------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Inspect bookkeeping SQLite DB.")
    ap.add_argument(
        "--db",
        type=str,
        required=True,
        help="Path to SQLite database file (e.g., ./database/bookkeeping.sqlite3)",
    )
    ap.add_argument("--count", action="store_true", help="Show total number of transactions")
    ap.add_argument("--summary", action="store_true", help="Show summary grouped by year")
    ap.add_argument("--list", type=int, metavar="YEAR", help="List all transactions for a given year")
    ap.add_argument("--head", type=int, metavar="N", help="Show the first N transactions in the DB")

    args = ap.parse_args()
    conn = open_db(Path(args.db))

    if args.count:
        cmd_count(conn)
    if args.summary:
        cmd_summary(conn)
    if args.list is not None:
        cmd_list_year(conn, args.list)
    if args.head is not None:
        cmd_head(conn, args.head)

    # If no flags given, show help
    if not any([args.count, args.summary, args.list, args.head]):
        print("\nNo action requested. Use one of:")
        print("  --count")
        print("  --summary")
        print("  --list YEAR")
        print("  --head N")
        print()
        ap.print_help()


if __name__ == "__main__":
    main()

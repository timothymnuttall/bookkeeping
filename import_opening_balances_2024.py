#!/usr/bin/env python3
"""
Load opening_balances for calendar 2024 from YE 2023 Trial Balance.

Preferred source:
  2024/collateral/Trial Balance Year Ended 31.12.2023.xlsx

Horse farming stock opening = TB €138,727 (Tim confirmed 2026-08-13).
"""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .accounts.openings import (
        OPENING_LEDGER_EXTRAS,
        build_2024_openings_from_tb,
        totals,
    )
    from .sqlite_writer import SQLiteWriter
except (ImportError, ModuleNotFoundError):
    from accounts.openings import (
        OPENING_LEDGER_EXTRAS,
        build_2024_openings_from_tb,
        totals,
    )
    from sqlite_writer import SQLiteWriter


DEFAULT_TB = Path(
    "/home/tim/development/accounts/2024/collateral/"
    "Trial Balance Year Ended 31.12.2023.xlsx"
)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Import 2024 opening balances from YE 2023 Trial Balance"
    )
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--tb", type=Path, default=DEFAULT_TB)
    ap.add_argument("--year", type=int, default=2024)
    args = ap.parse_args()

    if args.year != 2024:
        raise SystemExit("This importer targets year 2024 openings only.")
    if not args.tb.exists():
        raise SystemExit(f"TB file not found: {args.tb}")

    lines = build_2024_openings_from_tb(args.tb)
    store = SQLiteWriter(args.db)
    try:
        for code, name, atype, bal in OPENING_LEDGER_EXTRAS:
            store.ensure_ledger_account(code, name, atype, bal)
        stats = store.replace_opening_balances(args.year, lines)
        dr, cr = totals(lines)
        print(
            f"✅ Opening balances {args.year} from TB: {stats['rows']} lines "
            f"DR={dr/100:,.2f} CR={cr/100:,.2f} balanced={stats['balanced']}"
        )
        for ln in lines:
            side = "DR" if ln.debit_cents else "CR"
            amt = (ln.debit_cents or ln.credit_cents) / 100.0
            print(f"   {ln.account_code}  {side} {amt:>12,.2f}  {ln.notes[:70]}")
    finally:
        store.close()


if __name__ == "__main__":
    main()

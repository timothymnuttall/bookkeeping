#!/usr/bin/env python3
"""
main.py
-------
Farm Accounts / Bookkeeping automation.

Default path (SQLite cutover):
  PDF → parse → sync rule CSVs → SQLite transactions → ODSWriter

Regen reports without re-parsing:
  --regen-from-db

Escape hatch (ODS from in-memory parse, optional DB archive):
  --ods-from-memory [--store-to-db]

Rules only:
  --sync-rules
"""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .parser import Parser
    from .ods_writer import ODSWriter
    from .transaction_manager import TransactionManager
    from .sqlite_writer import SQLiteWriter
    from .csv_db_sync import RulesCsvSync, collateral_dir_from_parser_maps
    from .review_report import print_classification_summary, write_review_csv
except (ImportError, ModuleNotFoundError):
    from parser import Parser
    from ods_writer import ODSWriter
    from transaction_manager import TransactionManager
    from sqlite_writer import SQLiteWriter
    from csv_db_sync import RulesCsvSync, collateral_dir_from_parser_maps
    from review_report import print_classification_summary, write_review_csv


def _require_db_path(parser: Parser) -> Path:
    db_path = parser.get_db_path()
    if not db_path:
        raise RuntimeError(
            "database_path must be set in bookkeepingColumns.yaml "
            "(SQLite is the ODS source of truth)."
        )
    return Path(db_path)


def _collateral_dir(parser: Parser) -> Path | None:
    return collateral_dir_from_parser_maps(parser.map_raw_to_meaning)


def _sync_rules(store: SQLiteWriter, parser: Parser, debug: bool = False) -> None:
    collateral = _collateral_dir(parser)
    if collateral is None:
        print("⚠️  No collateral dir (map_raw_to_meaning unset); skipping rules sync")
        return
    desc = collateral / "description_rules.csv"
    clas = collateral / "classification_rules.csv"
    if not desc.exists() or not clas.exists():
        print(f"⚠️  Sprint 1 CSVs missing in {collateral}; skipping rules sync")
        return
    stats = RulesCsvSync(store, collateral, debug=debug).sync()
    print(f"📒 Rules synced from {collateral} ({stats.summary()})")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Farm Accounts PDF → SQLite → ODS automation."
    )
    ap.add_argument(
        "--config", required=True, type=Path, help="Path to bookkeepingColumns.yaml"
    )
    ap.add_argument("--year", required=True, type=int, help="Target accounting year")
    ap.add_argument("--debug", action="store_true", help="Enable verbose debug output")
    ap.add_argument(
        "--regen-from-db",
        action="store_true",
        help="Skip PDF parse; write ODS from existing SQLite data for --year",
    )
    ap.add_argument(
        "--ods-from-memory",
        action="store_true",
        help="Legacy: write ODS from parsed TransactionManager (not from SQLite)",
    )
    ap.add_argument(
        "--store-to-db",
        action="store_true",
        help="With --ods-from-memory, also archive parsed transactions to SQLite",
    )
    ap.add_argument(
        "--sync-rules",
        action="store_true",
        help="Sync year rule CSVs into SQLite then exit (no PDF/ODS)",
    )
    ap.add_argument(
        "--post-journals",
        action="store_true",
        help="Post draft cash journals from SQLite bank txns for --year then exit",
    )
    ap.add_argument(
        "--lock-year",
        action="store_true",
        help="Set review_status=LOCKED for all SQLite txns in --year then exit",
    )
    ap.add_argument(
        "--unlock-year",
        action="store_true",
        help="Set LOCKED txns in --year back to REVIEWED then exit",
    )
    ap.add_argument(
        "--locked-only",
        action="store_true",
        help="With --post-journals, only post LOCKED transactions",
    )
    ap.add_argument(
        "--skip-rules-sync",
        action="store_true",
        help="Do not sync CSVs into SQLite on the default path",
    )
    ap.add_argument(
        "--review-report",
        action="store_true",
        help="Write review_items_<year>.csv to the output dir",
    )
    args = ap.parse_args()

    if args.regen_from_db and args.ods_from_memory:
        raise SystemExit("Use only one of --regen-from-db or --ods-from-memory.")

    parser = Parser(config_path=args.config, debug=args.debug)
    output_path = parser.get_output_path()
    writer = ODSWriter(output_dir=output_path, debug=args.debug)

    if args.sync_rules:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            _sync_rules(store, parser, debug=args.debug)
        finally:
            store.close()
        return

    if args.lock_year and args.unlock_year:
        raise SystemExit("Use only one of --lock-year or --unlock-year.")

    if args.lock_year:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            stats = store.lock_year(args.year)
            if stats["total"] == 0:
                print(f"⚠️  No transactions in SQLite for {args.year} ({db_path}).")
                return
            print(
                f"🔒 Locked year {args.year}: updated={stats['updated']} "
                f"total={stats['total']} was={stats['before']}"
            )
            print(
                "   Note: a full PDF re-parse overwrites LOCKED; "
                "use --regen-from-db to refresh ODS without unlocking."
            )
        finally:
            store.close()
        return

    if args.unlock_year:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            stats = store.unlock_year(args.year)
            if stats["total"] == 0:
                print(f"⚠️  No transactions in SQLite for {args.year} ({db_path}).")
                return
            print(
                f"🔓 Unlocked year {args.year}: updated={stats['updated']} "
                f"total={stats['total']} was={stats['before']} "
                f"(LOCKED → REVIEWED)"
            )
        finally:
            store.close()
        return

    if args.post_journals:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            if store.count_year(args.year) == 0:
                print(f"⚠️  No transactions in SQLite for {args.year} ({db_path}).")
                return
            stats = store.post_journals_for_year(
                args.year, locked_only=args.locked_only, replace=True
            )
            print(
                f"📗 Journals for {args.year}: posted={stats['posted']} "
                f"skipped={stats['skipped']} review_flagged={stats['review_flagged']} "
                f"(DRAFT scaffolding; not a balanced YE TB)"
            )
        finally:
            store.close()
        return

    reporting_tm: TransactionManager

    if args.regen_from_db:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            if not args.skip_rules_sync:
                _sync_rules(store, parser, debug=args.debug)
            if store.count_year(args.year) == 0:
                print(f"⚠️  No transactions in SQLite for {args.year} ({db_path}).")
                return
            reporting_tm = store.load_year_as_manager(args.year)
            print(f"📘 ODS source: SQLite ({db_path}) — regen, no PDF parse")
        finally:
            store.close()

    elif args.ods_from_memory:
        reporting_tm = parser.parse()
        print("📘 ODS source: in-memory parse (--ods-from-memory)")
        if args.store_to_db:
            db_path = _require_db_path(parser)
            store = SQLiteWriter(db_path, debug=args.debug)
            try:
                if not args.skip_rules_sync:
                    _sync_rules(store, parser, debug=args.debug)
                n = store.write_year(reporting_tm, year=args.year)
                print(f"💾 Archived {n} transactions → {db_path}")
            finally:
                store.close()

    else:
        # Default cutover: parse → sync rules → SQLite → ODS from DB
        parsed_tm = parser.parse()
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            if not args.skip_rules_sync:
                _sync_rules(store, parser, debug=args.debug)
            n = store.write_year(parsed_tm, year=args.year)
            print(f"💾 Stored {n} transactions → {db_path}")
            reporting_tm = store.load_year_as_manager(args.year)
            print("📘 ODS source: SQLite (after store)")
        finally:
            store.close()

    transactions = reporting_tm.get_transactions_for_year(args.year)
    if not transactions:
        print(f"⚠️  No transactions found for {args.year}.")
        return

    print_classification_summary(transactions, args.year)
    writer.write_year(reporting_tm, args.year)
    print(f"✅ Done — processed {len(transactions)} transactions for {args.year}.")

    if args.review_report:
        out_dir = Path(output_path) if output_path else Path("./output")
        review_path = out_dir / f"review_items_{args.year}.csv"
        written = write_review_csv(transactions, review_path)
        print(f"📋 Review report: {written}")


if __name__ == "__main__":
    main()

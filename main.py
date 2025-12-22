#!/usr/bin/env python3
"""
main.py
-------
Farm Accounts / Bookkeeping automation — stable version.

Reads configuration from bookkeepingColumns,
parses all statement PDFs, filters transactions by year,
and writes accountant-ready .ods spreadsheets.
"""

import argparse
from pathlib import Path

from bookkeeping.parser import Parser
from bookkeeping.ods_writer import ODSWriter
from bookkeeping.transaction_manager import TransactionManager
from bookkeeping.sqlite_writer import SQLiteWriter

def main() -> None:
    ap = argparse.ArgumentParser(description="Farm Accounts PDF → ODS automation.")
    ap.add_argument("--config", required=True, type=Path, help="Path to bookkeepingColumns.yaml")
    ap.add_argument("--year", required=True, type=int, help="Target accounting year")
    ap.add_argument("--debug", action="store_true", help="Enable verbose debug output")
    ap.add_argument(
        "--store-to-db",
        action="store_true",
        help="Also archive all parsed transactions into a SQLite database",
    )
    args = ap.parse_args()

    # 🔹 1. Parse all PDFs into a TransactionManager
    parser = Parser(config_path=args.config, debug=args.debug)
    my_transaction_manager: TransactionManager = parser.parse()

    # 🔹 2. Get transactions for the specified year
#    print("main. Now calling get_transactions_for_year.. \n")
    transactions = my_transaction_manager.get_transactions_for_year(args.year)
    if not transactions:
        print(f"⚠️  No transactions found for {args.year}.")
        return

    # 🔹 3. Create ODSWriter (uses CSV mapping files)

    my_output_path:str = parser.get_output_path()
    writer:ODSWriter = ODSWriter(output_dir=my_output_path, debug=args.debug)

    # 4. Write month outgoings + normal incomings
    writer.write_outgoings(transaction_manager=my_transaction_manager, year=args.year)
    writer.write_incomings(transactions=transactions, year=args.year)

    print(f"✅ Done — processed {len(transactions)} transactions for {args.year}.")

    # New: optional DB archive
    if args.store_to_db:
        db_path:str = parser.get_db_path()
        if not db_path:
            raise RuntimeError(
                "database_path must be set in config when --store-to-db is used."
            )

        sqlite_writer = SQLiteWriter(Path(db_path), debug=args.debug)
        try:
            inserted = sqlite_writer.write_year(my_transaction_manager, year=args.year)
            if args.debug:
                print(f"Archived {inserted} transactions into {db_path}")
        finally:
            sqlite_writer.close()


if __name__ == "__main__":
    main()

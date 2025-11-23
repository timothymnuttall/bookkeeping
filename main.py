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

def main() -> None:
    ap = argparse.ArgumentParser(description="Farm Accounts PDF → ODS automation.")
    ap.add_argument("--config", required=True, type=Path, help="Path to bookkeepingColumns.yaml")
    ap.add_argument("--year", required=True, type=int, help="Target accounting year")
    ap.add_argument("--debug", action="store_true", help="Enable verbose debug output")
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


if __name__ == "__main__":
    main()

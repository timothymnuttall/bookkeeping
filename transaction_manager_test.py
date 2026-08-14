#!/usr/bin/env python3
"""
transaction_manager_test.py
---------------------------
Quick standalone test harness for TransactionManager.

Purpose:
  • Demonstrates TransactionManager’s functionality.
  • Validates chronological sorting, inflow/outflow logic, and summary methods.

Usage:
  python3 -m bookkeeping.transaction_manager_test
"""

try:
    from bookkeeping.transaction_manager import TransactionManager
    from bookkeeping.transaction import Transaction
except ModuleNotFoundError:
    from transaction_manager import TransactionManager
    from transaction import Transaction


def build_sample_transactions() -> TransactionManager:
    """Create a TransactionManager populated with sample Transactions."""
    tm = TransactionManager()

    # Create example transactions across different months and years
    tx_data = [
        # Year 2024
        ("05", "May", 2024, "POSC05MAY EIR HSQ", -12.99, -100.0),
        ("06", "May", 2024, "RevCom0509368850I0 SP", +138.34, 38.34),
        ("15", "Jun", 2024, "POS<> SuperValu", -54.12, -15.78),
        ("17", "Jun", 2024, "365 Online PETER BOL", -461.25, -477.03),
        ("22", "Jul", 2024, "RevCom050977001I0", +4227.68, 3750.65),
        # Year 2023
        ("12", "Dec", 2023, "POS<> Amazon.UK", -15.56, 974.32),
        ("25", "Dec", 2023, "RevCom050845621I0", +217.55, 1191.87),
    ]

    for day, month, year, desc, amount, balance in tx_data:
        txn_type = "inflow" if amount > 0 else "outflow"
        txn = Transaction(
            date=f"{day} {month} {year}",
            description=desc,
            type=txn_type,
            value=amount,
            raw_description=desc,
            normalizedDesc=desc,
            mapped_to_column="",
            balance=balance,
        )
        tm.add_transaction(txn)

    tm.sort_chronologically()
    return tm


def main() -> None:
    """Execute TransactionManager sanity checks."""
    tm = build_sample_transactions()

    print("\n============================")
    print("📘 TransactionManager Test")
    print("============================")
    print(f"Total transactions: {tm.count()}\n")

    print("All Transactions (chronological):")
    for t in tm.get_all_transactions():
        sign = "+" if t.amount > 0 else ""
        print(f"  {t.date_value:12} | {t.description[:30]:30} | {sign}{t.amount:8.2f}")

    # --- Yearly summary ---
    print("\nYearly Summary (2024):")
    print(tm.summarise_year(2024))

    # --- Monthly summary ---
    print("\nMonthly Summary (Jun 2024):")
    print(tm.summarise_month(2024, "Jun"))

    # --- Inflows / Outflows ---
    inflows = tm.get_incoming_transactions(2024, "Jun")
    outflows = tm.get_outgoing_transactions(2024, "Jun")
    print(f"\nInflows (Jun 2024): {[t.description for t in inflows]}")
    print(f"Outflows (Jun 2024): {[t.description for t in outflows]}")

    # --- Filtering by date ---
    print("\nTransactions for 5 May 2024:")
    may5 = tm.get_transactions_for_date(2024, "May", 5)
    for t in may5:
        print(f"  {t.date_value} | {t.description} | {t.amount:+.2f}")

    # --- Specific transaction ---
    desc_search = "SuperValu"
    found = tm.get_transaction_by_description(2024, "Jun", 15, desc_search)
    print(f"\nTransaction containing '{desc_search}': {found}")

    print("\n✅ TransactionManager test complete.\n")


if __name__ == "__main__":
    main()

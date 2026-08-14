"""
transaction_manager.py
----------------------
Manages all Transaction objects parsed from one or more PDF statements.

Responsibilities:
  • Maintain a master list of all Transaction objects.
  • Provide filtering by year, month, and day.
  • Provide convenient accessors for inflows, outflows, and summaries.
  • Support add/remove operations and counting.

Example:
    tm = TransactionManager()
    tm.add_transaction(Transaction(...))
    print(tm.count())
    may_txns = tm.get_transactions_for_month(2024, "May")
    inflows = tm.get_incoming_transactions(2024, "May")
"""

from __future__ import annotations
from typing import List, Optional
from dataclasses import dataclass

try:
    from .transaction import Transaction
except (ImportError, ModuleNotFoundError):
    from transaction import Transaction


class TransactionManager:
    """
    Central repository and query interface for Transaction objects.

    All parsing stages (via Parser → StatementPage → PageTransactions)
    feed transactions into this class, which maintains the complete list
    of all transactions across all PDFs.
    """

    # ------------------------------------------------------------------
    def __init__(self) -> None:
        self._transactions: List[Transaction] = []

    # ------------------------------------------------------------------
    # Basic CRUD Operations
    # ------------------------------------------------------------------
    def add_transaction(self, transaction: Transaction) -> None:
        """Add a single Transaction to the manager."""
        self._transactions.append(transaction)

    def remove_transaction(self, transaction: Transaction) -> None:
        """Remove a specific Transaction from the manager."""
        self._transactions = [t for t in self._transactions if t is not transaction]

    def clear(self) -> None:
        """Remove all transactions from the manager."""
        self._transactions.clear()

    def get_all_transactions(self) -> List[Transaction]:
        """Return a shallow copy of all transactions."""
        return list(self._transactions)

    def count(self) -> int:
        """Return total number of transactions."""
        return len(self._transactions)

    # ------------------------------------------------------------------
    # Filtering and Retrieval
    # ------------------------------------------------------------------
    def get_transactions_for_year(self, year: int) -> List[Transaction]:
        """Return all transactions for a given year."""
        return [t for t in self._transactions if t.year == year]

    def get_transactions_for_month(self, year: int, month: str) -> List[Transaction]:
        """Return all transactions for a given year and month (e.g. 'May')."""
        return [t for t in self._transactions if t.year == year and t.month.lower() == month.lower()]

    def get_transactions_for_date(self, year: int, month: str, day: int) -> List[Transaction]:
        """Return all transactions for a specific year, month, and day."""
        return [
            t
            for t in self._transactions
            if t.year == year and t.month.lower() == month.lower() and t.day == day
        ]

    def get_transaction_by_description(
        self, year: int, month: str, day: int, description: str
    ) -> Optional[Transaction]:
        """Return a specific transaction by matching description and date."""
        for t in self._transactions:
            if (
                t.year == year
                and t.month.lower() == month.lower()
                and t.day == day
                and description.lower() in t.description.lower()
            ):
                return t
        return None

    # ------------------------------------------------------------------
    # Inflows / Outflows
    # ------------------------------------------------------------------
    def get_incoming_transactions(self, year: int, month: Optional[str] = None) -> List[Transaction]:
        """
        Return all transactions representing inflows (amount > 0).
        Optionally filter by month.
        """
        if month:
            txns = self.get_transactions_for_month(year, month)
        else:
            txns = self.get_transactions_for_year(year)
        return [t for t in txns if t.get_type() == "inflow"]

    def get_outgoing_transactions(self, year: int, month: Optional[str] = None) -> List[Transaction]:
        """
        Return all transactions representing outflows (amount < 0).
        Optionally filter by month.
        """
        if month:
            txns = self.get_transactions_for_month(year, month)
        else:
            txns = self.get_transactions_for_year(year)
        return [t for t in txns if t.get_type() == "outflow"]

    # ------------------------------------------------------------------
    # Summaries
    # ------------------------------------------------------------------
    def summarise_year(self, year: int) -> dict:
        """Return total inflow, outflow, and net for a given year."""
        inflows = sum(t.amount for t in self.get_incoming_transactions(year))
        outflows = sum(abs(t.amount) for t in self.get_outgoing_transactions(year))
        return {
            "year": year,
            "count": len(self.get_transactions_for_year(year)),
            "inflow": round(inflows, 2),
            "outflow": round(outflows, 2),
            "net": round(inflows - outflows, 2),
        }

    def summarise_month(self, year: int, month: str) -> dict:
        """Return total inflow, outflow, and net for a given month."""
        inflows = sum(t.amount for t in self.get_incoming_transactions(year, month))
        outflows = sum(abs(t.amount) for t in self.get_outgoing_transactions(year, month))
        return {
            "year": year,
            "month": month,
            "count": len(self.get_transactions_for_month(year, month)),
            "inflow": round(inflows, 2),
            "outflow": round(outflows, 2),
            "net": round(inflows - outflows, 2),
        }

    # ------------------------------------------------------------------
    # Sorting / Utilities
    # ------------------------------------------------------------------
    def sort_chronologically(self) -> None:
        """Sort transactions in chronological order (in-place)."""
        self._transactions.sort(key=lambda t: (t.year, t.month, t.day))

    def __repr__(self) -> str:
        return f"<TransactionManager with {len(self._transactions)} transactions>"

    def printAllTransactions(self):
        print(f"Transactions detected: {len(self._transactions)}")
        for t in self._transactions:
            sign = "+" if t.amount >= 0 else "-"
            #                print(f"   {t.date_value} | {t.description[:45]:<45} | {sign}{abs(t.amount):.2f}")
            print(f"   {t.date_value} | {t.raw_description[:45]:<45}|{t.description[:45]:<45} | {sign}{abs(t.amount):.2f}| {t.balance}")

    

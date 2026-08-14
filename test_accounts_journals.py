#!/usr/bin/env python3
"""Tests for Stage 1 journal scaffolding."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

try:
    from .accounts.period import default_period_for_year
    from .accounts.mapper import BookkeepingToLedgerMapper, BANK_CODE, LOANS_CODE
    from .accounts.poster import JournalPoster
    from .sqlite_schema import SCHEMA_VERSION
    from .sqlite_writer import SQLiteWriter
    from .transaction import Transaction
    from .transaction_manager import TransactionManager
except (ImportError, ModuleNotFoundError):
    from accounts.period import default_period_for_year
    from accounts.mapper import BookkeepingToLedgerMapper, BANK_CODE, LOANS_CODE
    from accounts.poster import JournalPoster
    from sqlite_schema import SCHEMA_VERSION
    from sqlite_writer import SQLiteWriter
    from transaction import Transaction
    from transaction_manager import TransactionManager


class PeriodTests(unittest.TestCase):
    def test_default_2025_period(self) -> None:
        p = default_period_for_year(2025)
        self.assertEqual(p.tax_year, 2025)
        self.assertEqual(p.accounting_basis, "accrual")
        self.assertEqual(p.status, "draft")
        self.assertEqual(p.label, "2025-01-01_2025-12-31")


class MapperPosterTests(unittest.TestCase):
    def test_expense_outflow_balanced(self) -> None:
        txn = Transaction(
            date="12 Mar 2025",
            amount=250.0,
            direction="OUT",
            raw_description="365 online b and b",
            meaningful_description="veterinary expenses",
            transaction_type="EXPENSE",
            ledger_account="5020",
            transaction_uuid="exp-1",
        )
        entry = JournalPoster().build_entry(txn, draft=True)
        self.assertTrue(entry.is_balanced())
        self.assertEqual(entry.total_debits(), 25000)
        codes = {(ln.account_code, ln.debit_cents, ln.credit_cents) for ln in entry.lines}
        self.assertIn(("5020", 25000, 0), codes)
        self.assertIn((BANK_CODE, 0, 25000), codes)
        self.assertEqual(entry.status, "DRAFT")

    def test_loan_received_inflow(self) -> None:
        txn = Transaction(
            date="28 Nov 2025",
            amount=350.0,
            direction="IN",
            raw_description="365 Online 24237344",
            meaningful_description="loan repayment",
            transaction_type="LOAN_RECEIVED",
            ledger_account="2200",
            transaction_uuid="loan-in-1",
        )
        posting = BookkeepingToLedgerMapper().map_transaction(txn)
        self.assertEqual(posting.debit_code, BANK_CODE)
        self.assertEqual(posting.credit_code, LOANS_CODE)
        entry = JournalPoster().build_entry(txn)
        self.assertTrue(entry.is_balanced())
        self.assertEqual(entry.total_credits(), 35000)


class JournalPersistTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "j.sqlite3"
        self.store = SQLiteWriter(self.db_path)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_schema_v3_and_post(self) -> None:
        row = self.store.conn.execute(
            "SELECT MAX(version) AS v FROM schema_versions"
        ).fetchone()
        self.assertEqual(int(row["v"]), SCHEMA_VERSION)

        tm = TransactionManager()
        tm.add_transaction(
            Transaction(
                date="12 Mar 2025",
                amount=100.0,
                direction="OUT",
                raw_description="vet",
                meaningful_description="veterinary expenses",
                transaction_type="EXPENSE",
                ledger_account="5020",
                review_status="AUTO_CLASSIFIED",
                source_document="s.pdf",
                source_page=1,
            )
        )
        tm.add_transaction(
            Transaction(
                date="28 Nov 2025",
                amount=350.0,
                direction="IN",
                raw_description="365 Online 24237344",
                meaningful_description="loan repayment",
                transaction_type="LOAN_RECEIVED",
                ledger_account="2200",
                review_status="AUTO_CLASSIFIED",
                source_document="s.pdf",
                source_page=2,
            )
        )
        self.store.write_year(tm, 2025)
        stats = self.store.post_journals_for_year(2025)
        self.assertEqual(stats["posted"], 2)
        self.assertEqual(self.store.count_journals(2025), 2)

        # Re-post replaces
        stats2 = self.store.post_journals_for_year(2025)
        self.assertEqual(stats2["posted"], 2)
        self.assertEqual(self.store.count_journals(2025), 2)

        # Balanced lines in DB
        row = self.store.conn.execute(
            """
            SELECT SUM(debit_cents) AS d, SUM(credit_cents) AS c
            FROM journal_lines
            """
        ).fetchone()
        self.assertEqual(row["d"], row["c"])
        self.assertEqual(row["d"], 45000)


if __name__ == "__main__":
    unittest.main()

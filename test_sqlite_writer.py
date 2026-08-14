#!/usr/bin/env python3
"""Tests for MVP SQLite schema + faithful Transaction store."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

try:
    from .sqlite_schema import SCHEMA_VERSION
    from .sqlite_writer import SQLiteWriter, euros_to_cents, stable_transaction_uuid
    from .transaction import Transaction
    from .transaction_manager import TransactionManager
except (ImportError, ModuleNotFoundError):
    from sqlite_schema import SCHEMA_VERSION
    from sqlite_writer import SQLiteWriter, euros_to_cents, stable_transaction_uuid
    from transaction import Transaction
    from transaction_manager import TransactionManager


class SQLiteWriterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.sqlite3"
        self.writer = SQLiteWriter(self.db_path)

    def tearDown(self) -> None:
        self.writer.close()
        self.tmp.cleanup()

    def test_schema_version_applied(self) -> None:
        row = self.writer.conn.execute(
            "SELECT MAX(version) AS v FROM schema_versions"
        ).fetchone()
        self.assertEqual(int(row["v"]), SCHEMA_VERSION)

    def test_mvp_tables_exist(self) -> None:
        names = {
            r[0]
            for r in self.writer.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        for required in (
            "source_documents",
            "bank_accounts",
            "transactions",
            "counterparties",
            "bookkeeping_categories",
            "transaction_types",
            "ledger_accounts",
            "description_mapping_rules",
            "transaction_classification_history",
        ):
            self.assertIn(required, names)

    def test_write_year_roundtrip_frozen_fields(self) -> None:
        txn = Transaction(
            date="28 Nov 2025",
            amount=350.0,
            direction="IN",
            raw_description="365 Online 24237344",
            normalised_description="365 online 24237344",
            meaningful_description="loan repayment",
            bookkeeping_category="Other Income",
            counterparty="Bank of Ireland Loans",
            transaction_type="LOAN_RECEIVED",
            ledger_account="2200",
            capital_or_revenue="UNKNOWN",
            business_percentage=0,
            review_status="AUTO_CLASSIFIED",
            review_required=False,
            source_document="statement.pdf",
            source_page=13,
            confidence=100,
            mapped_to_column="Other Income",
        )
        tm = TransactionManager()
        tm.add_transaction(txn)

        n = self.writer.write_year(tm, 2025)
        self.assertEqual(n, 1)

        expected_uuid = stable_transaction_uuid(
            transaction_date="28 Nov 2025",
            amount_cents=euros_to_cents(350.0),
            direction="IN",
            raw_description="365 Online 24237344",
            source_document="statement.pdf",
            source_page=13,
            occurrence=0,
        )
        row = self.writer.load_transaction(expected_uuid)
        self.assertIsNotNone(row)
        assert row is not None
        self.assertEqual(row["amount_cents"], euros_to_cents(350.0))
        self.assertEqual(row["direction"], "IN")
        self.assertEqual(row["transaction_type"], "LOAN_RECEIVED")
        self.assertEqual(row["meaningful_description"], "loan repayment")
        self.assertEqual(row["mapped_to_column"], "Other Income")
        self.assertEqual(row["source_page"], 13)
        self.assertIsNotNone(row["transaction_type_id"])
        self.assertIsNotNone(row["ledger_account_id"])
        self.assertIsNotNone(row["counterparty_id"])

    def test_upsert_updates_classification(self) -> None:
        def make(meaning: str, category: str) -> TransactionManager:
            tm = TransactionManager()
            tm.add_transaction(
                Transaction(
                    date="01 Jan 2025",
                    amount=10.0,
                    direction="OUT",
                    raw_description="TEST",
                    meaningful_description=meaning,
                    bookkeeping_category=category,
                    transaction_type="EXPENSE",
                    ledger_account="5020",
                    source_document="stmt.pdf",
                    source_page=1,
                )
            )
            return tm

        self.writer.write_year(make("sundry", ""), 2025)
        self.writer.write_year(make("veterinary expenses", "creditors"), 2025)
        self.assertEqual(self.writer.count_year(2025), 1)
        row = self.writer.conn.execute(
            "SELECT meaningful_description, bookkeeping_category FROM transactions WHERE year=2025"
        ).fetchone()
        self.assertEqual(row["meaningful_description"], "veterinary expenses")
        self.assertEqual(row["bookkeeping_category"], "creditors")

    def test_rerun_does_not_duplicate(self) -> None:
        def make_tm() -> TransactionManager:
            tm = TransactionManager()
            for _ in range(2):
                tm.add_transaction(
                    Transaction(
                        date="08 Sep 2025",
                        amount=30.0,
                        direction="OUT",
                        raw_description="POS07SEP PREMIER LOTT",
                        meaningful_description="personal",
                        source_document="stmt.pdf",
                        source_page=8,
                    )
                )
            return tm

        self.assertEqual(self.writer.write_year(make_tm(), 2025), 2)
        self.assertEqual(self.writer.write_year(make_tm(), 2025), 2)
        self.assertEqual(self.writer.count_year(2025), 2)
        uuids = {
            r[0]
            for r in self.writer.conn.execute(
                "SELECT transaction_uuid FROM transactions WHERE year=2025"
            )
        }
        self.assertEqual(len(uuids), 2)

    def test_load_year_rebuilds_transaction(self) -> None:
        txn = Transaction(
            date="28 Nov 2025",
            amount=350.0,
            direction="IN",
            raw_description="365 Online 24237344",
            meaningful_description="loan repayment",
            bookkeeping_category="Other Income",
            counterparty="Bank of Ireland Loans",
            transaction_type="LOAN_RECEIVED",
            ledger_account="2200",
            mapped_to_column="Other Income",
            source_document="stmt.pdf",
            source_page=13,
            confidence=100,
        )
        tm = TransactionManager()
        tm.add_transaction(txn)
        self.writer.write_year(tm, 2025)

        loaded = self.writer.load_year_as_manager(2025)
        got = loaded.get_transactions_for_year(2025)
        self.assertEqual(len(got), 1)
        t = got[0]
        self.assertEqual(t.direction, "IN")
        self.assertEqual(t.amount, 350.0)
        self.assertEqual(t.meaningful_description, "loan repayment")
        self.assertEqual(t.mapped_to_column, "Other Income")
        self.assertEqual(t.get_type(), "inflow")
        self.assertEqual(t.source_page, 13)

    def test_lock_year(self) -> None:
        tm = TransactionManager()
        tm.add_transaction(
            Transaction(
                date="05 Sep 2024",
                amount=400.0,
                direction="IN",
                raw_description="365 noneill",
                meaningful_description="sale of fencing",
                bookkeeping_category="Other Income",
                transaction_type="INCOME",
                ledger_account="4200",
                review_status="AUTO_CLASSIFIED",
                source_document="stmt.pdf",
                source_page=1,
            )
        )
        self.writer.write_year(tm, 2024)
        stats = self.writer.lock_year(2024)
        self.assertEqual(stats["updated"], 1)
        row = self.writer.conn.execute(
            "SELECT review_status, review_required FROM transactions WHERE year=2024"
        ).fetchone()
        self.assertEqual(row["review_status"], "LOCKED")
        self.assertEqual(row["review_required"], 0)
        unlocked = self.writer.unlock_year(2024)
        self.assertEqual(unlocked["updated"], 1)
        row2 = self.writer.conn.execute(
            "SELECT review_status FROM transactions WHERE year=2024"
        ).fetchone()
        self.assertEqual(row2["review_status"], "REVIEWED")


if __name__ == "__main__":
    unittest.main()

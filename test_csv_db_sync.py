#!/usr/bin/env python3
"""Tests for CSV → SQLite rules sync."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

try:
    from .csv_db_sync import RulesCsvSync
    from .sqlite_writer import SQLiteWriter
except (ImportError, ModuleNotFoundError):
    from csv_db_sync import RulesCsvSync
    from sqlite_writer import SQLiteWriter


class RulesCsvSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.db_path = root / "test.sqlite3"
        self.collateral = root / "collateral"
        self.collateral.mkdir()

        (self.collateral / "counterparties.csv").write_text(
            "name,type,phone,email,notes\n"
            "B and B Veterinary,SUPPLIER,,,\n"
            "eircom ltd,EMPLOYER,,,\n",
            encoding="utf-8",
        )
        (self.collateral / "classification_rules.csv").write_text(
            "meaning,bookkeeping_category,transaction_type,ledger_account,"
            "business_percentage,review_required\n"
            "veterinary expenses,creditors,EXPENSE,5020,100,FALSE\n"
            "salary,Salary,INCOME,4300,100,FALSE\n"
            "shed clearance,creditors,EXPENSE,6300,100,FALSE\n",
            encoding="utf-8",
        )
        (self.collateral / "description_rules.csv").write_text(
            "pattern,meaning,counterparty,match_type,priority,review_required\n"
            "365 online b and b,veterinary expenses,B and B Veterinary,CONTAINS,100,FALSE\n"
            "h01550,salary,eircom ltd,CONTAINS,100,FALSE\n"
            "365 online power joe,shed clearance,Joe Power,CONTAINS,100,FALSE\n",
            encoding="utf-8",
        )

        self.store = SQLiteWriter(self.db_path)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_sync_loads_rules_and_lookups(self) -> None:
        stats = RulesCsvSync(self.store, self.collateral).sync()
        self.assertEqual(stats.description_rules, 3)
        self.assertGreaterEqual(stats.counterparties, 2)
        self.assertGreaterEqual(stats.categories, 2)

        cps = {
            r[0]
            for r in self.store.conn.execute("SELECT name FROM counterparties")
        }
        self.assertIn("B and B Veterinary", cps)
        self.assertIn("Joe Power", cps)  # auto-created from description rule

        cat = self.store.conn.execute(
            "SELECT code FROM bookkeeping_categories WHERE name='Salary'"
        ).fetchone()
        self.assertIsNotNone(cat)

        # Stub ledger 6300 created from classification
        led = self.store.conn.execute(
            "SELECT account_code FROM ledger_accounts WHERE account_code='6300'"
        ).fetchone()
        self.assertIsNotNone(led)

        rule = self.store.conn.execute(
            """
            SELECT meaningful_description, match_type, priority
            FROM description_mapping_rules
            WHERE pattern = '365 online b and b'
            """
        ).fetchone()
        self.assertEqual(rule["meaningful_description"], "veterinary expenses")
        self.assertEqual(rule["match_type"], "CONTAINS")

        # FKs populated
        joined = self.store.conn.execute(
            """
            SELECT c.name AS counterparty, t.code AS ttype, l.account_code AS ledger
            FROM description_mapping_rules r
            LEFT JOIN counterparties c ON c.id = r.counterparty_id
            LEFT JOIN transaction_types t ON t.id = r.transaction_type_id
            LEFT JOIN ledger_accounts l ON l.id = r.ledger_account_id
            WHERE r.pattern = 'h01550'
            """
        ).fetchone()
        self.assertEqual(joined["counterparty"], "eircom ltd")
        self.assertEqual(joined["ttype"], "INCOME")
        self.assertEqual(joined["ledger"], "4300")

    def test_resync_replaces_description_rules(self) -> None:
        RulesCsvSync(self.store, self.collateral).sync()
        (self.collateral / "description_rules.csv").write_text(
            "pattern,meaning,counterparty,match_type,priority,review_required\n"
            "only one pattern,salary,eircom ltd,CONTAINS,50,FALSE\n",
            encoding="utf-8",
        )
        stats = RulesCsvSync(self.store, self.collateral).sync()
        self.assertEqual(stats.description_rules, 1)
        n = self.store.conn.execute(
            "SELECT COUNT(*) AS n FROM description_mapping_rules"
        ).fetchone()["n"]
        self.assertEqual(n, 1)


if __name__ == "__main__":
    unittest.main()

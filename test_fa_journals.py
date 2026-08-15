#!/usr/bin/env python3
"""Tests for YE FA depreciation journals + register."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from accounts.fa_journals import (
    DEP_EXPENSE_EQUIPMENT,
    DEP_EXPENSE_MOTOR,
    EQUIPMENT_ACCUM_CODE,
    MOTOR_ACCUM_CODE,
    YE_2024_FA_BASE,
    build_ye_fa_dep_entries,
    fa_register_rows,
    with_additions,
)
from sqlite_writer import SQLiteWriter


class TestFaJournals(unittest.TestCase):
    def test_provisional_dep_entries(self) -> None:
        figs = with_additions(
            YE_2024_FA_BASE,
            equipment_additions=1000.0,
            motor_additions=500.0,
        )
        entries = build_ye_fa_dep_entries(2024, figs)
        self.assertEqual(len(entries), 2)  # buildings €0 omitted
        by = {e.source_transaction_uuid: e for e in entries}
        eq = by["ye-fa:2024:dep-equipment"]
        mv = by["ye-fa:2024:dep-motor"]
        self.assertTrue(eq.review_required)
        self.assertEqual(eq.total_debits(), 20800)
        self.assertIn(
            (DEP_EXPENSE_EQUIPMENT, 20800, 0),
            {(ln.account_code, ln.debit_cents, ln.credit_cents) for ln in eq.lines},
        )
        self.assertIn(
            (EQUIPMENT_ACCUM_CODE, 0, 20800),
            {(ln.account_code, ln.debit_cents, ln.credit_cents) for ln in eq.lines},
        )
        self.assertEqual(mv.total_debits(), 56300)
        self.assertIn(
            (DEP_EXPENSE_MOTOR, 56300, 0),
            {(ln.account_code, ln.debit_cents, ln.credit_cents) for ln in mv.lines},
        )
        self.assertIn(
            (MOTOR_ACCUM_CODE, 0, 56300),
            {(ln.account_code, ln.debit_cents, ln.credit_cents) for ln in mv.lines},
        )

    def test_register_nbv(self) -> None:
        figs = with_additions(
            YE_2024_FA_BASE,
            equipment_additions=33_925.80,
            motor_additions=6_118.99,
        )
        rows = {r["cost_code"]: r for r in fa_register_rows(figs)}
        self.assertEqual(rows["1500"]["close_cost"], 38450.80)
        self.assertEqual(rows["1500"]["close_accum"], 4529.0)
        self.assertEqual(rows["1500"]["nbv"], 33921.80)
        self.assertEqual(rows["1510"]["close_cost"], 18818.99)
        self.assertEqual(rows["1510"]["dep_charge"], 563.0)

    def test_post_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "t.sqlite3"
            store = SQLiteWriter(db)
            try:
                s1 = store.post_ye_fa_journals(
                    2024, equipment_dep=208.0, motor_dep=563.0, buildings_dep=0.0
                )
                self.assertEqual(s1["posted"], 2)
                s2 = store.post_ye_fa_journals(
                    2024, equipment_dep=208.0, motor_dep=563.0, buildings_dep=0.0
                )
                self.assertEqual(s2["posted"], 2)
                n = store.conn.execute(
                    "SELECT COUNT(*) AS n FROM journal_entries "
                    "WHERE source_transaction_uuid LIKE 'ye-fa:%'"
                ).fetchone()["n"]
                self.assertEqual(int(n), 2)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()

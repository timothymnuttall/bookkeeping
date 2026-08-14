#!/usr/bin/env python3
"""Tests for 2024 openings (YE 2023 TB preferred)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

try:
    from .accounts.openings import (
        CAPITAL_CODE,
        STOCK_CODE,
        STOCK_HIT_CODE,
        SUSPENSE_CODE,
        balance_with_suspense_plug,
        build_2024_openings_from_tb,
        build_2024_provisional_openings,
        totals,
        OpeningBalanceLine,
    )
    from .accounts.stock_schedule import lower_of_cost_nrv_total
    from .sqlite_writer import SQLiteWriter
except (ImportError, ModuleNotFoundError):
    from accounts.openings import (
        CAPITAL_CODE,
        STOCK_CODE,
        STOCK_HIT_CODE,
        SUSPENSE_CODE,
        balance_with_suspense_plug,
        build_2024_openings_from_tb,
        build_2024_provisional_openings,
        totals,
        OpeningBalanceLine,
    )
    from accounts.stock_schedule import lower_of_cost_nrv_total
    from sqlite_writer import SQLiteWriter

TB = Path(
    "/home/tim/development/accounts/2024/collateral/"
    "Trial Balance Year Ended 31.12.2023.xlsx"
)
STOCK = Path(
    "/home/tim/development/accounts/2025/collateral/"
    "Closing Stock Schedule 31.12.2025.ods"
)
BS = Path(
    "/home/tim/development/accounts/2025/collateral/"
    "Balance Sheet Lead Schedules.xlsx.ods"
)


@unittest.skipUnless(TB.exists(), "YE 2023 TB xlsx not present")
class OpeningsFromTbTests(unittest.TestCase):
    def test_tb_openings_balanced_no_suspense(self) -> None:
        lines = build_2024_openings_from_tb(TB)
        dr, cr = totals(lines)
        self.assertEqual(dr, cr)
        self.assertFalse(any(ln.account_code == SUSPENSE_CODE for ln in lines))
        stock = next(ln for ln in lines if ln.account_code == STOCK_CODE)
        self.assertEqual(stock.debit_cents, 13872700)
        hit = next(ln for ln in lines if ln.account_code == STOCK_HIT_CODE)
        self.assertEqual(hit.debit_cents, 2500000)
        self.assertTrue(any(ln.account_code == CAPITAL_CODE for ln in lines))

    def test_persist(self) -> None:
        lines = build_2024_openings_from_tb(TB)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.sqlite3"
            store = SQLiteWriter(db)
            try:
                stats = store.replace_opening_balances(2024, lines)
                self.assertTrue(stats["balanced"])
                n = store.conn.execute(
                    "SELECT COUNT(*) AS n FROM opening_balances"
                ).fetchone()["n"]
                self.assertEqual(n, len(lines))
                sus = store.conn.execute(
                    "SELECT COUNT(*) AS n FROM opening_balances WHERE account_code='9999'"
                ).fetchone()["n"]
                self.assertEqual(sus, 0)
            finally:
                store.close()


@unittest.skipUnless(STOCK.exists(), "stock schedule ODS not present")
class StockScheduleTests(unittest.TestCase):
    def test_2023_lower_of_footer(self) -> None:
        total, notes = lower_of_cost_nrv_total(STOCK, 2023)
        self.assertEqual(total, 83060.0)
        self.assertIn("2023", notes)


@unittest.skipUnless(STOCK.exists() and BS.exists(), "legacy sources missing")
class LegacyOpeningsTests(unittest.TestCase):
    def test_legacy_still_builds(self) -> None:
        lines = build_2024_provisional_openings(bs_leads_ods=BS, stock_ods=STOCK)
        dr, cr = totals(lines)
        self.assertEqual(dr, cr)


class PlugTests(unittest.TestCase):
    def test_plug_credits_when_assets_exceed_liabilities(self) -> None:
        lines = balance_with_suspense_plug(
            [OpeningBalanceLine("1200", debit_cents=10000, notes="x")]
        )
        dr, cr = totals(lines)
        self.assertEqual(dr, cr)
        plug = next(ln for ln in lines if ln.account_code == SUSPENSE_CODE)
        self.assertEqual(plug.credit_cents, 10000)


if __name__ == "__main__":
    unittest.main()

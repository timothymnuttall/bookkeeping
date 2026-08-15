#!/usr/bin/env python3
"""Tests for YE stock schedule footer + stock journals."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from accounts.stock_journals import (
    STOCK_CODE,
    STOCK_HIT_CODE,
    STOCK_MOVEMENT_CODE,
    YE_2024_STOCK,
    build_ye_stock_entries,
)
from accounts.stock_schedule import footer_total_from_column, lower_of_cost_nrv_total
from sqlite_writer import SQLiteWriter


class TestStockFooter(unittest.TestCase):
    def test_footer_prefers_total_over_positive_delta(self) -> None:
        rows = [
            ["Header"],
            ["x"],
            ["a"] + [""] * 15 + ["31/12/2023"],
            ["animal", ""] + [""] * 14 + ["100"],
            ["", ""] + [""] * 14 + ["138727"],
            ["", ""] + [""] * 14 + ["2906"],
        ]
        self.assertEqual(footer_total_from_column(rows, 16), 138727.0)

    def test_footer_skips_negative_delta(self) -> None:
        rows = [
            ["", ""] + [""] * 14 + ["99707"],
            ["", ""] + [""] * 14 + ["-36520"],
        ]
        self.assertEqual(footer_total_from_column(rows, 16), 99707.0)


class TestYeStockJournals(unittest.TestCase):
    def test_build_2024_movements(self) -> None:
        entries = build_ye_stock_entries(2024, YE_2024_STOCK)
        self.assertEqual(len(entries), 2)
        by_src = {e.source_transaction_uuid: e for e in entries}
        farming = by_src["ye-stock:2024:farming"]
        hit = by_src["ye-stock:2024:hit"]
        self.assertTrue(farming.is_balanced())
        self.assertTrue(hit.is_balanced())
        self.assertEqual(farming.total_debits(), 3902000)
        farm_codes = {
            (ln.account_code, ln.debit_cents, ln.credit_cents) for ln in farming.lines
        }
        self.assertIn((STOCK_MOVEMENT_CODE, 3902000, 0), farm_codes)
        self.assertIn((STOCK_CODE, 0, 3902000), farm_codes)
        self.assertEqual(hit.total_debits(), 215880)
        hit_codes = {
            (ln.account_code, ln.debit_cents, ln.credit_cents) for ln in hit.lines
        }
        self.assertIn((STOCK_MOVEMENT_CODE, 215880, 0), hit_codes)
        self.assertIn((STOCK_HIT_CODE, 0, 215880), hit_codes)

    def test_post_ye_stock_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "t.sqlite3"
            store = SQLiteWriter(db)
            try:
                fig = YE_2024_STOCK
                stats = store.post_ye_stock_journals(
                    2024,
                    farming_open=fig.farming_open,
                    farming_close=fig.farming_close,
                    hit_open=fig.hit_open,
                    hit_close=fig.hit_close,
                )
                self.assertEqual(stats["posted"], 2)
                self.assertEqual(store.count_journals(2024), 2)
                stats2 = store.post_ye_stock_journals(
                    2024,
                    farming_open=fig.farming_open,
                    farming_close=fig.farming_close,
                    hit_open=fig.hit_open,
                    hit_close=fig.hit_close,
                )
                self.assertEqual(stats2["posted"], 2)
                self.assertEqual(store.count_journals(2024), 2)
            finally:
                store.close()


class TestStockScheduleFile(unittest.TestCase):
    STOCK = Path(
        "/home/tim/development/accounts/2024/collateral/"
        "Closing Stock Schedule 31.12.2024_final.ods"
    )

    @unittest.skipUnless(STOCK.exists(), "2024 stock schedule not present")
    def test_live_schedule_totals(self) -> None:
        t23, _ = lower_of_cost_nrv_total(self.STOCK, 2023)
        t24, _ = lower_of_cost_nrv_total(self.STOCK, 2024)
        self.assertEqual(t23, 138727.0)
        self.assertEqual(t24, 99707.0)


if __name__ == "__main__":
    unittest.main()

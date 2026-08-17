#!/usr/bin/env python3
"""Tests for draft trial balance builder."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from accounts.openings import OpeningBalanceLine, STOCK_CODE, STOCK_HIT_CODE
from accounts.stock_journals import YE_2024_STOCK
from accounts.trial_balance import build_trial_balance_from_maps
from sqlite_writer import SQLiteWriter


class TestTrialBalance(unittest.TestCase):
    def test_build_from_maps(self) -> None:
        tb = build_trial_balance_from_maps(
            2024,
            openings=[
                {
                    "account_code": "1000",
                    "account_name": "Bank",
                    "debit_cents": 10000,
                    "credit_cents": 0,
                },
                {
                    "account_code": "3000",
                    "account_name": "Capital",
                    "debit_cents": 0,
                    "credit_cents": 10000,
                },
            ],
            movements=[
                {"account_code": "1000", "debit_cents": 0, "credit_cents": 2500},
                {"account_code": "5000", "debit_cents": 2500, "credit_cents": 0},
            ],
        )
        by = {ln.account_code: ln for ln in tb.lines}
        self.assertEqual(by["1000"].closing_debit_cents, 7500)
        self.assertEqual(by["5000"].closing_debit_cents, 2500)
        self.assertEqual(by["3000"].closing_credit_cents, 10000)
        self.assertTrue(tb.closing_balanced())

    def test_sqlite_openings_plus_stock_journals(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "t.sqlite3"
            store = SQLiteWriter(db)
            try:
                fig = YE_2024_STOCK
                store.replace_opening_balances(
                    2024,
                    [
                        OpeningBalanceLine(
                            STOCK_CODE,
                            debit_cents=int(round(fig.farming_open * 100)),
                            notes="farming stock",
                        ),
                        OpeningBalanceLine(
                            STOCK_HIT_CODE,
                            debit_cents=int(round(fig.hit_open * 100)),
                            notes="HIT stock",
                        ),
                        OpeningBalanceLine(
                            "3000",
                            credit_cents=int(
                                round((fig.farming_open + fig.hit_open) * 100)
                            ),
                            notes="capital",
                        ),
                    ],
                )
                store.post_ye_stock_journals(
                    2024,
                    farming_open=fig.farming_open,
                    farming_close=fig.farming_close,
                    hit_open=fig.hit_open,
                    hit_close=fig.hit_close,
                )
                tb = store.build_draft_trial_balance(2024)
                self.assertTrue(tb.closing_balanced())
                by = {ln.account_code: ln for ln in tb.lines}
                self.assertEqual(
                    by[STOCK_CODE].closing_debit_cents,
                    int(round(fig.farming_close * 100)),
                )
                self.assertEqual(
                    by[STOCK_HIT_CODE].closing_debit_cents,
                    int(round(fig.hit_close * 100)),
                )
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()

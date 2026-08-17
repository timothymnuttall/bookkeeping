#!/usr/bin/env python3
"""Tests for YE closing journals and openings roll-forward."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from accounts.closing_journals import (
    build_closing_entries,
    closing_bs_opening_lines,
)
from accounts.openings import OpeningBalanceLine, totals
from accounts.trial_balance import TrialBalance, TrialBalanceLine
from sqlite_writer import SQLiteWriter


class TestClosingJournals(unittest.TestCase):
    def test_build_clears_pnl_into_capital(self) -> None:
        tb = TrialBalance(
            year=2024,
            lines=[
                TrialBalanceLine("1000", "Bank", opening_debit_cents=60_000),
                TrialBalanceLine(
                    "3000", "Capital", opening_credit_cents=100_000
                ),
                TrialBalanceLine(
                    "4200", "Income", period_credit_cents=50_000
                ),
                TrialBalanceLine(
                    "6200", "Expense", period_debit_cents=40_000
                ),
                TrialBalanceLine(
                    "3200", "Drawings", period_debit_cents=50_000
                ),
            ],
        )
        # DR: bank 60k + exp 40k + draw 50k = 150k; CR: cap 100k + inc 50k = 150k
        self.assertTrue(tb.closing_balanced())
        entries = build_closing_entries(2024, tb)
        self.assertEqual(len(entries), 2)
        for e in entries:
            self.assertTrue(e.is_balanced())
            self.assertTrue(e.source_transaction_uuid.startswith("ye-close:"))

    def test_sqlite_close_and_roll_forward(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "t.sqlite3"
            store = SQLiteWriter(db)
            try:
                store.replace_opening_balances(
                    2024,
                    [
                        OpeningBalanceLine("1000", debit_cents=100_000, notes="bank"),
                        OpeningBalanceLine(
                            "3000", credit_cents=100_000, notes="cap"
                        ),
                    ],
                )
                # Post a simple expense via ye-stock-like path: use closing builder
                # after inventing period movements with a manual journal through
                # post_ye_closing on a TB that has period activity — seed via
                # replace is openings only; add expense via raw SQL journal.
                period_id = store.ensure_accounting_period(2024)
                cur = store.conn.cursor()
                cur.execute(
                    """
                    INSERT INTO journal_entries (
                        entry_uuid, period_id, entry_date, narration,
                        source_transaction_uuid, status, review_required,
                        created_at, updated_at
                    ) VALUES ('u1', ?, '01 Jun 2024', 'spend', 'cash:1',
                              'DRAFT', 0, 't', 't')
                    """,
                    (period_id,),
                )
                eid = int(cur.lastrowid)
                cur.execute(
                    """
                    INSERT INTO journal_lines (
                        journal_entry_id, line_no, account_code,
                        debit_cents, credit_cents, memo
                    ) VALUES (?, 1, '6200', 2500, 0, NULL),
                             (?, 2, '1000', 0, 2500, NULL)
                    """,
                    (eid, eid),
                )
                store.conn.commit()

                s1 = store.post_ye_closing_journals(2024)
                self.assertTrue(s1["pnl_cleared"])
                self.assertGreaterEqual(s1["posted"], 1)

                tb = store.build_draft_trial_balance(2024)
                # P&L should be zero; bank 975; capital 975 credit
                by = {ln.account_code: ln for ln in tb.lines}
                self.assertEqual(by["6200"].closing_debit_cents, 0)
                self.assertEqual(by["6200"].closing_credit_cents, 0)
                self.assertEqual(by["1000"].closing_debit_cents, 97_500)

                stats = store.roll_forward_openings(2024, 2025)
                self.assertTrue(stats["balanced"])
                self.assertEqual(stats["rows"], 2)
                loaded = store.load_opening_balances(2025)
                by_o = {r["account_code"]: r for r in loaded}
                self.assertEqual(by_o["1000"]["debit_cents"], 97_500)
                self.assertEqual(by_o["3000"]["credit_cents"], 97_500)
                d, c = totals(
                    [
                        OpeningBalanceLine(
                            r["account_code"],
                            debit_cents=r["debit_cents"],
                            credit_cents=r["credit_cents"],
                        )
                        for r in loaded
                    ]
                )
                self.assertEqual(d, c)
            finally:
                store.close()

    def test_roll_forward_refuses_open_pnl(self) -> None:
        tb = TrialBalance(
            year=2024,
            lines=[
                TrialBalanceLine("1000", "Bank", opening_debit_cents=50_000),
                TrialBalanceLine(
                    "3000", "Capital", opening_credit_cents=40_000
                ),
                TrialBalanceLine(
                    "6200", "Expense", period_debit_cents=10_000
                ),
            ],
        )
        with self.assertRaises(ValueError):
            closing_bs_opening_lines(tb, from_year=2024)


if __name__ == "__main__":
    unittest.main()

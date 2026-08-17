#!/usr/bin/env python3
"""Tests for YE BS leads journals."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from accounts.bs_leads_journals import (
    CAPITAL_CODE,
    DEBTORS_CODE,
    LOAN_TERM_CODE,
    YE_2024_BS_LEADS,
    build_ye_bs_lead_entries,
)
from sqlite_writer import SQLiteWriter
from accounts.openings import OpeningBalanceLine


class TestBsLeadsJournals(unittest.TestCase):
    def test_build_entries(self) -> None:
        entries = build_ye_bs_lead_entries(
            2024,
            debtors_open=356.48,
            accruals_open=1557.0,
            term_loan_open=104030.62,
            mortgage_open=39229.33,
            cu_loan_open=5756.75,
            figures=YE_2024_BS_LEADS,
        )
        self.assertEqual(len(entries), 5)
        by = {e.source_transaction_uuid: e for e in entries}
        self.assertIn("ye-bs:2024:debtors-clear-opening", by)
        self.assertIn("ye-bs:2024:loan-term", by)
        debt = by["ye-bs:2024:debtors-clear-opening"]
        self.assertEqual(debt.total_debits(), 35648)
        term = by["ye-bs:2024:loan-term"]
        self.assertEqual(term.total_debits(), 10403062)
        codes = {(ln.account_code, ln.debit_cents, ln.credit_cents) for ln in term.lines}
        self.assertIn((LOAN_TERM_CODE, 10403062, 0), codes)
        self.assertIn((CAPITAL_CODE, 0, 10403062), codes)

    def test_post_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "t.sqlite3"
            store = SQLiteWriter(db)
            try:
                store.replace_opening_balances(
                    2024,
                    [
                        OpeningBalanceLine("1100", debit_cents=35648),
                        OpeningBalanceLine("2010", credit_cents=155700),
                        OpeningBalanceLine("2210", credit_cents=10403062),
                        OpeningBalanceLine("2220", credit_cents=3922933),
                        OpeningBalanceLine("2230", credit_cents=575675),
                        OpeningBalanceLine("3000", credit_cents=14800018),
                    ],
                )
                s1 = store.post_ye_bs_leads_journals(2024)
                self.assertEqual(s1["posted"], 5)
                s2 = store.post_ye_bs_leads_journals(2024)
                self.assertEqual(s2["posted"], 5)
                n = store.conn.execute(
                    "SELECT COUNT(*) AS n FROM journal_entries "
                    "WHERE source_transaction_uuid LIKE 'ye-bs:%'"
                ).fetchone()["n"]
                self.assertEqual(int(n), 5)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()

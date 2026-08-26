#!/usr/bin/env python3
"""Tests for Xilinx SPS / Pershing share CGT journals."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from accounts.share_cgt_journals import (
    CGT_PAYABLE_CODE,
    SHARE_CGT_2024,
    build_share_cgt_entries,
)
from accounts.openings import CAPITAL_CODE, INVESTMENTS_CODE
from accounts.financial_statements import DRAWINGS_CODE
from sqlite_writer import SQLiteWriter


class TestShareCgtFigures(unittest.TestCase):
    def test_mercer_base_and_cgt(self) -> None:
        fig = SHARE_CGT_2024
        self.assertEqual(fig.base_cost_euros, 11_722.56)
        self.assertEqual(fig.chargeable_gain_euros, 110_549.18)
        self.assertEqual(fig.cgt_euros, 36_481.23)
        self.assertEqual(fig.late_filing_surcharge_euros, 3_648.12)
        self.assertEqual(fig.total_payable_euros, 40_129.35)


class TestShareCgtJournals(unittest.TestCase):
    def test_build_entries(self) -> None:
        entries = build_share_cgt_entries(2024)
        self.assertEqual(len(entries), 3)
        by_src = {e.source_transaction_uuid: e for e in entries}
        reclass = by_src["ye-cgt:2024:shares-reclass"]
        cgt = by_src["ye-cgt:2024:shares-cgt"]
        surcharge = by_src["ye-cgt:2024:shares-surcharge"]
        self.assertTrue(reclass.is_balanced())
        self.assertTrue(cgt.is_balanced())
        self.assertTrue(surcharge.is_balanced())
        self.assertEqual(reclass.total_debits(), 12_227_174)
        reclass_codes = {
            (ln.account_code, ln.debit_cents, ln.credit_cents) for ln in reclass.lines
        }
        self.assertIn((INVESTMENTS_CODE, 12_227_174, 0), reclass_codes)
        self.assertIn((CAPITAL_CODE, 0, 12_227_174), reclass_codes)
        self.assertEqual(cgt.total_debits(), 3_648_123)
        cgt_codes = {
            (ln.account_code, ln.debit_cents, ln.credit_cents) for ln in cgt.lines
        }
        self.assertIn((DRAWINGS_CODE, 3_648_123, 0), cgt_codes)
        self.assertIn((CGT_PAYABLE_CODE, 0, 3_648_123), cgt_codes)
        self.assertEqual(surcharge.total_debits(), 364_812)
        sur_codes = {
            (ln.account_code, ln.debit_cents, ln.credit_cents) for ln in surcharge.lines
        }
        self.assertIn((DRAWINGS_CODE, 364_812, 0), sur_codes)
        self.assertIn((CGT_PAYABLE_CODE, 0, 364_812), sur_codes)

    def test_post_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "t.sqlite3"
            store = SQLiteWriter(db)
            try:
                stats = store.post_share_cgt_journals(2024)
                self.assertEqual(stats["posted"], 3)
                self.assertEqual(stats["cgt"], 36_481.23)
                self.assertEqual(stats["surcharge"], 3_648.12)
                self.assertEqual(store.count_journals(2024), 3)
                stats2 = store.post_share_cgt_journals(2024)
                self.assertEqual(stats2["posted"], 3)
                self.assertEqual(store.count_journals(2024), 3)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()

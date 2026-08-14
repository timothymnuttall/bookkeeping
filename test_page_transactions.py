#!/usr/bin/env python3
"""Tests for PageTransactions classification wiring (Sprint 1 Step 3)."""

from __future__ import annotations

import unittest
from pathlib import Path

try:
    from .page_transactions import PageTransactions
    from .transaction_mapper import TransactionMapper
except (ImportError, ModuleNotFoundError):
    from page_transactions import PageTransactions
    from transaction_mapper import TransactionMapper


ROOT = Path(__file__).resolve().parent


class PageTransactionsClassifyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mapper = TransactionMapper(
            ROOT / "map_raw_to_meaning.csv",
            ROOT / "map_meaning_to_column.csv",
        )

    def test_vet_line_populates_accounting_fields(self) -> None:
        lines = ["12 Mar 2025 365 online b and b 250.00 1000.00"]
        parser = PageTransactions(lines=lines, mapper=self.mapper, source_page=3)
        parser.parse_transactions()
        txns = parser.getTransactions()
        self.assertEqual(len(txns), 1)
        txn = txns[0]
        self.assertEqual(txn.direction, "OUT")
        self.assertEqual(txn.amount, 250.0)
        self.assertEqual(txn.meaningful_description.lower(), "vet")
        self.assertEqual(txn.bookkeeping_category.lower(), "creditors")
        self.assertEqual(txn.mapped_to_column.lower(), "creditors")
        self.assertEqual(txn.ledger_account, "5020")
        self.assertEqual(txn.transaction_type, "EXPENSE")
        self.assertEqual(txn.capital_or_revenue, "REVENUE")
        self.assertIn("B and B", txn.counterparty)
        self.assertEqual(txn.review_status, "AUTO_CLASSIFIED")
        self.assertFalse(txn.review_required)
        self.assertEqual(txn.confidence, 100)
        self.assertEqual(txn.source_page, 3)
        # ODS legacy accessors
        self.assertEqual(txn.get_description().lower(), "vet")
        self.assertEqual(txn.get_mapped_column().lower(), "creditors")
        self.assertEqual(txn.get_type(), "outflow")

    def test_unknown_merchant_flagged_for_review(self) -> None:
        lines = ["12 Mar 2025 COMPLETELY UNKNOWN MERCHANT XYZ 10.00 100.00"]
        parser = PageTransactions(lines=lines, mapper=self.mapper)
        parser.parse_transactions()
        txn = parser.getTransactions()[0]
        self.assertEqual(txn.review_status, "UNREVIEWED")
        self.assertTrue(txn.review_required)
        self.assertIsNone(txn.confidence)
        self.assertEqual(txn.mapped_to_column, "Drawings")

    def test_unknown_credit_defaults_to_other_income_not_drawings(self) -> None:
        """Unmatched Payments-in must not inherit the Drawings unmatched default."""
        lines = ["25 Jan 2024 CHQM CR 906494 3691 356.48"]
        parser = PageTransactions(
            lines=lines,
            mapper=self.mapper,
            line_directions=["IN"],
        )
        parser.parse_transactions()
        txn = parser.getTransactions()[0]
        self.assertEqual(txn.direction, "IN")
        self.assertEqual(txn.review_status, "UNREVIEWED")
        self.assertTrue(txn.review_required)
        self.assertEqual(txn.bookkeeping_category, "Other Income")
        self.assertEqual(txn.mapped_to_column, "Other Income")
        self.assertNotEqual(txn.mapped_to_column.lower(), "drawings")

    def test_employment_income_not_farm_revenue(self) -> None:
        from page_transactions import _capital_or_revenue_from_type

        self.assertEqual(_capital_or_revenue_from_type("EMPLOYMENT_INCOME"), "UNKNOWN")
        self.assertEqual(_capital_or_revenue_from_type("INVESTMENT_SALE"), "CAPITAL")
        self.assertEqual(_capital_or_revenue_from_type("INCOME"), "REVENUE")
        self.assertEqual(_capital_or_revenue_from_type("EXPENSE"), "REVENUE")

    def test_personal_match_auto_classified_but_needs_review(self) -> None:
        lines = ["12 Mar 2025 posc<> supervalu groceries 54.12 100.00"]
        parser = PageTransactions(lines=lines, mapper=self.mapper)
        parser.parse_transactions()
        txn = parser.getTransactions()[0]
        self.assertEqual(txn.meaningful_description.lower(), "personal")
        self.assertEqual(txn.review_status, "AUTO_CLASSIFIED")
        self.assertTrue(txn.review_required)
        self.assertEqual(txn.confidence, 40)
        self.assertEqual(txn.transaction_type, "DRAWINGS")
        self.assertEqual(txn.business_percentage, 0)

    def test_column_direction_overrides_365_online_heuristic(self) -> None:
        """Payments-in 365 Online must be IN (loan credit), not forced OUT."""
        lines = ["28 Nov 2025 365 Online 24237344 350.00"]
        parser = PageTransactions(
            lines=lines,
            mapper=self.mapper,
            line_directions=["IN"],
        )
        parser.parse_transactions()
        txn = parser.getTransactions()[0]
        self.assertEqual(txn.direction, "IN")
        self.assertEqual(txn.get_type(), "inflow")
        self.assertEqual(txn.amount, 350.0)

    def test_column_direction_out_still_outflow(self) -> None:
        lines = ["19 Aug 2025 365 Online 24237344 2500.00 5423.56"]
        parser = PageTransactions(
            lines=lines,
            mapper=self.mapper,
            line_directions=["OUT"],
        )
        parser.parse_transactions()
        txn = parser.getTransactions()[0]
        self.assertEqual(txn.direction, "OUT")
        self.assertEqual(txn.amount, 2500.0)

    def test_loan_repayment_in_becomes_loan_received(self) -> None:
        lines = ["28 Nov 2025 365 Online 24237344 350.00"]
        # Use 2025 rules if available beside repo; else skip semantic assert
        from pathlib import Path
        year_desc = Path("/home/tim/development/accounts/2025/collateral/description_rules.csv")
        year_cls = Path("/home/tim/development/accounts/2025/collateral/classification_rules.csv")
        if not (year_desc.exists() and year_cls.exists()):
            self.skipTest("2025 collateral rules not present")
        mapper = TransactionMapper(year_desc, year_cls)
        parser = PageTransactions(
            lines=lines,
            mapper=mapper,
            line_directions=["IN"],
        )
        parser.parse_transactions()
        txn = parser.getTransactions()[0]
        self.assertEqual(txn.direction, "IN")
        self.assertEqual(txn.meaningful_description.lower(), "loan repayment")
        self.assertEqual(txn.transaction_type, "LOAN_RECEIVED")
        self.assertEqual(txn.mapped_to_column.lower(), "other income")


if __name__ == "__main__":
    unittest.main()

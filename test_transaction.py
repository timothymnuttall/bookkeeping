#!/usr/bin/env python3
"""
test_transaction.py
-------------------
Construction and compatibility tests for the Sprint 1 Transaction model.
"""

from __future__ import annotations

import unittest

try:
    from .transaction import Transaction
except (ImportError, ModuleNotFoundError):
    from transaction import Transaction


class TransactionConstructionTests(unittest.TestCase):
    def test_legacy_kwargs_map_to_canonical_fields(self) -> None:
        txn = Transaction(
            date="05 May 2024",
            description="Veterinary",
            type="outflow",
            value=250.0,
            raw_description="POS ABC VETS",
            normalizedDesc="pos abc vets",
            mapped_to_column="Creditors",
        )
        self.assertEqual(txn.amount, 250.0)
        self.assertEqual(txn.direction, "OUT")
        self.assertEqual(txn.meaningful_description, "Veterinary")
        self.assertEqual(txn.normalised_description, "pos abc vets")
        self.assertEqual(txn.mapped_to_column, "Creditors")
        self.assertEqual(txn.type, "outflow")
        self.assertEqual(txn.value, 250.0)
        self.assertEqual(txn.description, "Veterinary")
        self.assertEqual(txn.normalizedDesc, "pos abc vets")
        self.assertEqual(txn.get_value(), 250.0)
        self.assertEqual(txn.get_type(), "outflow")
        self.assertEqual(txn.get_description(), "Veterinary")
        self.assertEqual(txn.get_year(), 2024)
        self.assertEqual(txn.get_month(), "May")
        self.assertEqual(txn.get_day(), 5)

    def test_canonical_kwargs(self) -> None:
        txn = Transaction(
            date="12 Mar 2025",
            amount=425.0,
            direction="OUT",
            raw_description="POS ABC VETS",
            normalised_description="pos abc vets",
            meaningful_description="Veterinary Fees",
            counterparty="ABC Veterinary Clinic",
            bookkeeping_category="VET",
            transaction_type="EXPENSE",
            ledger_account="5020",
            capital_or_revenue="REVENUE",
            business_percentage=100,
            review_status="AUTO_CLASSIFIED",
            confidence=100,
            source_document="Jan2025.pdf",
            source_page=3,
        )
        self.assertEqual(txn.direction, "OUT")
        self.assertEqual(txn.counterparty, "ABC Veterinary Clinic")
        self.assertEqual(txn.ledger_account, "5020")
        self.assertEqual(txn.review_status, "AUTO_CLASSIFIED")
        self.assertEqual(txn.confidence, 100)
        self.assertEqual(txn.source_document, "Jan2025.pdf")
        self.assertEqual(txn.source_page, 3)
        self.assertTrue(txn.transaction_uuid)

    def test_inflow_legacy_type(self) -> None:
        txn = Transaction(
            date="06 May 2024",
            description="RevCom",
            type="inflow",
            value=138.34,
            raw_description="RevCom0509368850I0 SP",
        )
        self.assertEqual(txn.direction, "IN")
        self.assertEqual(txn.type, "inflow")
        self.assertEqual(txn.amount, 138.34)

    def test_defaults_for_new_accounting_fields(self) -> None:
        txn = Transaction(date="01 Jan 2025", amount=1.0, direction="OUT")
        self.assertEqual(txn.review_status, "UNREVIEWED")
        self.assertEqual(txn.capital_or_revenue, "UNKNOWN")
        self.assertEqual(txn.business_percentage, 100)
        self.assertEqual(txn.counterparty, "")
        self.assertEqual(txn.ledger_account, "")
        self.assertEqual(txn.transaction_type, "")
        self.assertIsNone(txn.confidence)
        self.assertTrue(len(txn.transaction_uuid) > 0)

    def test_uuid_stable_when_provided(self) -> None:
        txn = Transaction(
            date="01 Jan 2025",
            amount=10.0,
            direction="IN",
            transaction_uuid="fixed-uuid-001",
        )
        self.assertEqual(txn.transaction_uuid, "fixed-uuid-001")

    def test_invalid_direction_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Transaction(date="01 Jan 2025", amount=1.0, direction="SIDEWAYS")

    def test_invalid_review_status_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Transaction(
                date="01 Jan 2025",
                amount=1.0,
                direction="OUT",
                review_status="DONE",
            )

    def test_setters_update_canonical_fields(self) -> None:
        txn = Transaction(
            date="05 May 2024",
            description="Old",
            type="outflow",
            value=10.0,
        )
        txn.set_description("New meaning")
        txn.set_type("inflow")
        txn.set_value(-99.5)
        txn.set_normalized_desc("norm")
        self.assertEqual(txn.meaningful_description, "New meaning")
        self.assertEqual(txn.direction, "IN")
        self.assertEqual(txn.amount, 99.5)
        self.assertEqual(txn.normalised_description, "norm")


if __name__ == "__main__":
    unittest.main()

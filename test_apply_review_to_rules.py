#!/usr/bin/env python3
"""Tests for review CSV shape and apply_review_to_rules."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

try:
    from .apply_review_to_rules import apply_review
    from .review_report import REVIEW_CSV_FIELDS, write_review_csv
    from .transaction import Transaction
except (ImportError, ModuleNotFoundError):
    from apply_review_to_rules import apply_review
    from review_report import REVIEW_CSV_FIELDS, write_review_csv
    from transaction import Transaction


class ApplyReviewTests(unittest.TestCase):
    def test_review_csv_has_apply_and_pattern_columns(self) -> None:
        txn = Transaction(
            date="02 Jan 2025",
            amount=20,
            direction="OUT",
            raw_description="to a/c 82627228 so loan",
            normalised_description="to a/c 82627228 so loan",
            meaningful_description="agri loan",
            review_status="AUTO_CLASSIFIED",
            review_required=True,
            confidence=40,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = write_review_csv([txn], Path(tmp) / "review.csv")
            with open(path, encoding="utf-8") as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, REVIEW_CSV_FIELDS)
                row = next(reader)
            self.assertEqual(row["apply"], "")
            self.assertIn("82627228", row["pattern"])
            self.assertEqual(row["meaningful_description"], "agri loan")

    def test_apply_upserts_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            collateral = tmp_path / "collateral"
            collateral.mkdir()
            # Seed empty-ish Sprint 1 files
            for name, header in [
                (
                    "description_rules.csv",
                    "pattern,meaning,counterparty,match_type,priority,review_required\n",
                ),
                (
                    "classification_rules.csv",
                    "meaning,bookkeeping_category,transaction_type,ledger_account,business_percentage,review_required\n",
                ),
                ("counterparties.csv", "name,type,phone,email,notes\n"),
            ]:
                (collateral / name).write_text(header, encoding="utf-8")

            review = tmp_path / "review.csv"
            review.write_text(
                "apply,pattern,meaningful_description,counterparty,counterparty_type,"
                "bookkeeping_category,transaction_type,ledger_account,business_percentage,"
                "rule_review_required\n"
                "yes,to a/c 82627228 so,agri loan,Bank of Ireland,BANK,"
                "bank int,LOAN_REPAYMENT,2200,100,false\n"
                ",ignore me,should skip,,,,,,,\n",
                encoding="utf-8",
            )

            stats = apply_review(review, collateral)
            self.assertEqual(stats["applied"], 1)
            self.assertEqual(stats["skipped"], 1)
            self.assertEqual(stats["description_inserted"], 1)
            self.assertEqual(stats["classification_inserted"], 1)
            self.assertEqual(stats["counterparties_inserted"], 1)

            desc = (collateral / "description_rules.csv").read_text(encoding="utf-8")
            self.assertIn("Bank of Ireland", desc)
            self.assertIn("agri loan", desc)
            clas = (collateral / "classification_rules.csv").read_text(encoding="utf-8")
            self.assertIn("LOAN_REPAYMENT", clas)
            self.assertIn("2200", clas)
            cps = (collateral / "counterparties.csv").read_text(encoding="utf-8")
            self.assertIn("BANK", cps)

            # Second apply updates rather than duplicates
            stats2 = apply_review(review, collateral)
            self.assertEqual(stats2["description_updated"], 1)
            self.assertEqual(stats2["classification_updated"], 1)


if __name__ == "__main__":
    unittest.main()

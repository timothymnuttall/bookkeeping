#!/usr/bin/env python3
"""Tests for review_report helpers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

try:
    from .review_report import (
        print_classification_summary,
        transactions_needing_review,
        write_review_csv,
    )
    from .transaction import Transaction
except (ImportError, ModuleNotFoundError):
    from review_report import (
        print_classification_summary,
        transactions_needing_review,
        write_review_csv,
    )
    from transaction import Transaction


class ReviewReportTests(unittest.TestCase):
    def test_needing_review_filters(self) -> None:
        ok = Transaction(
            date="01 Jan 2025",
            amount=10,
            direction="OUT",
            review_status="AUTO_CLASSIFIED",
            review_required=False,
            confidence=100,
        )
        needs = Transaction(
            date="02 Jan 2025",
            amount=20,
            direction="OUT",
            review_status="AUTO_CLASSIFIED",
            review_required=True,
            confidence=40,
            review_reason="personal",
        )
        unknown = Transaction(
            date="03 Jan 2025",
            amount=30,
            direction="OUT",
            review_status="UNREVIEWED",
            review_required=True,
        )
        got = transactions_needing_review([ok, needs, unknown])
        self.assertEqual(len(got), 2)

    def test_write_review_csv(self) -> None:
        txn = Transaction(
            date="02 Jan 2025",
            amount=20,
            direction="OUT",
            raw_description="pos amazon",
            meaningful_description="personal",
            review_status="AUTO_CLASSIFIED",
            review_required=True,
            confidence=40,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = write_review_csv([txn], Path(tmp) / "review.csv")
            text = path.read_text(encoding="utf-8")
            self.assertIn("personal", text)
            self.assertIn("review_required", text)


if __name__ == "__main__":
    unittest.main()

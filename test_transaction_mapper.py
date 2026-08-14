#!/usr/bin/env python3
"""Tests for Sprint 1 CSV mapping / TransactionMapper continuity."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

try:
    from .transaction_mapper import TransactionMapper
except (ImportError, ModuleNotFoundError):
    from transaction_mapper import TransactionMapper


ROOT = Path(__file__).resolve().parent


class Sprint1CsvMapperTests(unittest.TestCase):
    def test_repo_sprint1_csvs_auto_discovered(self) -> None:
        mapper = TransactionMapper(
            ROOT / "map_raw_to_meaning.csv",
            ROOT / "map_meaning_to_column.csv",
        )
        self.assertTrue(mapper.using_sprint1_csvs)
        meaning, column = mapper.map_description("365 online b and b vet bill")
        self.assertEqual(meaning.lower(), "vet")
        self.assertEqual(column.lower(), "creditors")

        rich = mapper.classify("365 online b and b vet bill")
        self.assertEqual(rich.ledger_account, "5020")
        self.assertEqual(rich.transaction_type, "EXPENSE")
        self.assertIn("B and B", rich.counterparty)

    def test_legacy_fallback_when_sprint1_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            raw = tmp_path / "map_raw_to_meaning.csv"
            meaning = tmp_path / "map_meaning_to_column.csv"
            raw.write_text(
                "keyword,meaning,type,priority,case_sensitive\n"
                "abc vets,vet,substring,100,false\n",
                encoding="utf-8",
            )
            meaning.write_text(
                "meaning,column,type,priority,case_sensitive\n"
                "vet,creditors,substring,100,false\n",
                encoding="utf-8",
            )
            mapper = TransactionMapper(raw, meaning)
            self.assertFalse(mapper.using_sprint1_csvs)
            m, col = mapper.map_description("pos abc vets dublin")
            self.assertEqual(m, "vet")
            self.assertEqual(col, "creditors")

    def test_unmatched_defaults_to_drawings_and_review(self) -> None:
        mapper = TransactionMapper(
            ROOT / "map_raw_to_meaning.csv",
            ROOT / "map_meaning_to_column.csv",
        )
        rich = mapper.classify("COMPLETELY UNKNOWN MERCHANT XYZ")
        self.assertTrue(rich.review_required)
        self.assertEqual(rich.bookkeeping_category, "Drawings")


if __name__ == "__main__":
    unittest.main()

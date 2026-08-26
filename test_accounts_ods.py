#!/usr/bin/env python3
"""Tests for accounts ODS export (Opening TB + milestones)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from odf.opendocument import load
from odf.table import Table, TableRow, TableCell
from odf.text import P

from accounts.accounts_ods import write_accounts_workbook
from sqlite_writer import SQLiteWriter
from accounts.openings import OpeningBalanceLine


def _cell_text(cell) -> str:
    texts = []
    for p_el in cell.getElementsByType(P):
        if p_el.firstChild and hasattr(p_el.firstChild, "data"):
            texts.append(str(p_el.firstChild.data))
    if texts:
        return " ".join(texts).strip()
    val = cell.getAttribute("value")
    return str(val).strip() if val is not None else ""


class TestAccountsOdsExport(unittest.TestCase):
    def test_write_opening_tb_and_milestones(self) -> None:
        lines = [
            {
                "account_code": "1000",
                "account_name": "Bank",
                "debit_cents": 10000,
                "credit_cents": 0,
                "notes": "test",
            },
            {
                "account_code": "3000",
                "account_name": "Capital",
                "debit_cents": 0,
                "credit_cents": 10000,
                "notes": "test",
            },
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Accounts_2024.ods"
            write_accounts_workbook(
                year=2024, opening_lines=lines, output_path=path
            )
            self.assertTrue(path.exists())
            doc = load(str(path))
            names = [
                t.getAttribute("name")
                for t in doc.spreadsheet.getElementsByType(Table)
            ]
            self.assertEqual(names, ["Milestones", "Opening_TB"])
            tb = next(
                t
                for t in doc.spreadsheet.getElementsByType(Table)
                if t.getAttribute("name") == "Opening_TB"
            )
            rows = tb.getElementsByType(TableRow)
            self.assertGreaterEqual(len(rows), 4)
            first = [_cell_text(c) for c in rows[1].getElementsByType(TableCell)]
            self.assertEqual(first[0], "1000")

    def test_write_includes_draft_tb(self) -> None:
        lines = [
            {
                "account_code": "1000",
                "account_name": "Bank",
                "debit_cents": 10000,
                "credit_cents": 0,
                "notes": "test",
            },
            {
                "account_code": "3000",
                "account_name": "Capital",
                "debit_cents": 0,
                "credit_cents": 10000,
                "notes": "test",
            },
        ]
        draft_rows = [
            {
                "account_code": "1000",
                "account_name": "Bank",
                "opening_debit": 100.0,
                "opening_credit": 0.0,
                "period_debit": 0.0,
                "period_credit": 25.0,
                "closing_debit": 75.0,
                "closing_credit": 0.0,
            },
            {
                "account_code": "3000",
                "account_name": "Capital",
                "opening_debit": 0.0,
                "opening_credit": 100.0,
                "period_debit": 0.0,
                "period_credit": 0.0,
                "closing_debit": 0.0,
                "closing_credit": 100.0,
            },
            {
                "account_code": "5000",
                "account_name": "Expense",
                "opening_debit": 0.0,
                "opening_credit": 0.0,
                "period_debit": 25.0,
                "period_credit": 0.0,
                "closing_debit": 25.0,
                "closing_credit": 0.0,
            },
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Accounts_2024.ods"
            write_accounts_workbook(
                year=2024,
                opening_lines=lines,
                output_path=path,
                draft_tb_rows=draft_rows,
                draft_tb_meta={
                    "opening_debit": 100.0,
                    "opening_credit": 100.0,
                    "period_debit": 25.0,
                    "period_credit": 25.0,
                    "closing_debit": 100.0,
                    "closing_credit": 100.0,
                    "closing_balanced": True,
                },
            )
            doc = load(str(path))
            names = [
                t.getAttribute("name")
                for t in doc.spreadsheet.getElementsByType(Table)
            ]
            self.assertIn("Draft_TB", names)

    def test_write_includes_journals(self) -> None:
        lines = [
            {
                "account_code": "1000",
                "account_name": "Bank",
                "debit_cents": 10000,
                "credit_cents": 0,
                "notes": "test",
            },
            {
                "account_code": "3000",
                "account_name": "Capital",
                "debit_cents": 0,
                "credit_cents": 10000,
                "notes": "test",
            },
        ]
        journal_rows = [
            {
                "entry_date": "29 Feb 2024",
                "kind": "cash",
                "source_uuid": "abc-123",
                "narration": "Pershing IN",
                "status": "DRAFT",
                "review_required": "Y",
                "line_no": 1,
                "account_code": "1000",
                "account_name": "Bank",
                "debit": 122271.74,
                "credit": 0.0,
                "memo": "",
            },
            {
                "entry_date": "29 Feb 2024",
                "kind": "cash",
                "source_uuid": "abc-123",
                "narration": "Pershing IN",
                "status": "DRAFT",
                "review_required": "Y",
                "line_no": 2,
                "account_code": "1400",
                "account_name": "Investments",
                "debit": 0.0,
                "credit": 122271.74,
                "memo": "",
            },
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Accounts_2024.ods"
            write_accounts_workbook(
                year=2024,
                opening_lines=lines,
                output_path=path,
                journal_rows=journal_rows,
            )
            doc = load(str(path))
            names = [
                t.getAttribute("name")
                for t in doc.spreadsheet.getElementsByType(Table)
            ]
            self.assertEqual(names, ["Milestones", "Opening_TB", "Journals"])
            jtab = next(
                t
                for t in doc.spreadsheet.getElementsByType(Table)
                if t.getAttribute("name") == "Journals"
            )
            self.assertGreaterEqual(len(jtab.getElementsByType(TableRow)), 3)

    def test_load_opening_balances_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "t.sqlite3"
            store = SQLiteWriter(db)
            try:
                store.replace_opening_balances(
                    2024,
                    [
                        OpeningBalanceLine("1000", debit_cents=365117, notes="bank"),
                        OpeningBalanceLine(
                            "3000", credit_cents=365117, notes="capital"
                        ),
                    ],
                )
                loaded = store.load_opening_balances(2024)
                self.assertEqual(len(loaded), 2)
                by_code = {r["account_code"]: r for r in loaded}
                self.assertEqual(by_code["1000"]["debit_cents"], 365117)
                self.assertEqual(by_code["3000"]["credit_cents"], 365117)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()

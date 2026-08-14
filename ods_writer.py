#!/usr/bin/env python3
"""
ods_writer.py — FIXED VERSION
Writes parsed and mapped transactions to LibreOffice-compatible .ods spreadsheets
with proper numeric cell types (so formulas work).
"""

from __future__ import annotations
from pathlib import Path
from typing import List, Dict, Any
from odf.opendocument import OpenDocumentSpreadsheet
from odf.table import Table, TableRow, TableCell
from odf.text import P

try:
    from .transaction_manager import TransactionManager
    from .transaction import Transaction
except (ImportError, ModuleNotFoundError):
    from transaction_manager import TransactionManager
    from transaction import Transaction


class ODSWriter:
    """
    Bookkeeping ODS reports from classified Transaction data.

    After the SQLite cutover, load a TransactionManager from the database
    (``SQLiteWriter.load_year_as_manager``) and pass that to ``write_year``.
    """

    DEFAULT_OUTGOINGS_HEADERS = [
        "Date", "Ch No.", "Description", "Total",
        "Creditors", "Motor", "Phone/Internet", "Cash", "Drawings",
        "Bank Charges/Interest", "Fixed Cap", "Sundry", "Narrative"
    ]

    DEFAULT_INCOMINGS_HEADERS = [
        "Date", "Total", "Salary", "Expenses",
        "Revenue", "Sales",
        "Other Income", "Narrative"
    ]

    MONTH_NAMES = [
        "January", "February", "March", "April",
        "May", "June", "July", "August",
        "September", "October", "November", "December"
    ]

    def __init__(self, output_dir: Path, debug: bool = False) -> None:
        self.output_dir = Path(output_dir)
        self.debug = debug
        self.cfg = {}   # usually assigned by caller

    # ----------------------------------------------------------
    # 🔧 FIX: correct numeric vs text cell creation
    # ----------------------------------------------------------
    def _make_cell(self, value):
        """Return a TableCell with correct value-type."""
        if value in ("", None):
            return TableCell()

        # If value is already numeric
        if isinstance(value, (int, float)):
            return TableCell(valuetype="float", value=float(value))

        # If value is a string that LOOKS like a number
        if isinstance(value, str):
            v = value.strip()
            try:
                num = float(v)
                return TableCell(valuetype="float", value=num)
            except ValueError:
                pass

        # Otherwise treat as text
        cell = TableCell(valuetype="string")
        cell.addElement(P(text=str(value)))
        return cell

    # ----------------------------------------------------------
    def _make_row(self, cells: List[Any]) -> TableRow:
        """Create a row using numeric or text cells correctly."""
        row = TableRow()
        for val in cells:
            row.addElement(self._make_cell(val))
        return row

    # ----------------------------------------------------------
    def _create_spreadsheet(self, title: str, headers: List[str]):
        doc = OpenDocumentSpreadsheet()
        table = Table(name=title)
        table.addElement(self._make_row(headers))
        doc.spreadsheet.addElement(table)
        return doc, table

    # ----------------------------------------------------------
    def _get_headers(self, key: str, fallback: List[str]) -> List[str]:
        try:
            return self.cfg.get("spreadsheet", {}).get(key, fallback)
        except Exception:
            return fallback

    # ----------------------------------------------------------
    def write_year(self, transaction_manager: TransactionManager, year: int) -> tuple[Path, Path]:
        """Write outgoings + incomings ODS for ``year`` from a manager (usually DB-backed)."""
        outgoings = self.write_outgoings(transaction_manager, year)
        incomings = self.write_incomings(
            transaction_manager.get_transactions_for_year(year), year
        )
        return outgoings, incomings

    # ----------------------------------------------------------
    def write_outgoings(self, transaction_manager: TransactionManager, year: int) -> Path:
        out_path = self.output_dir / f"bookkeeping_outgoings_{year}.ods"
        self.output_dir.mkdir(parents=True, exist_ok=True)

        doc = OpenDocumentSpreadsheet()
        headers = self._get_headers("columns", self.DEFAULT_OUTGOINGS_HEADERS)
        col_index = {h.lower(): i for i, h in enumerate(headers)}

        for month_idx, month_name in enumerate(self.MONTH_NAMES, start=1):
            txns = transaction_manager.get_outgoing_transactions(year, month_name)
            if not txns:
                continue

            table = Table(name=month_name)
            table.addElement(self._make_row(headers))

            col_totals = [0.0] * len(headers)

            for txn in txns:
                mapped_col = (txn.get_mapped_column() or "Sundry").lower()
                mapped_idx = col_index.get(mapped_col, col_index.get("sundry"))

                row = [""] * len(headers)
                row[col_index["date"]] = txn.date_str
                row[col_index["description"]] = txn.get_description()
                row[col_index["total"]] = txn.get_value()

                if 0 <= mapped_idx < len(row):
                    row[mapped_idx] = txn.get_value()

                # Compute totals (using numeric raw values)
                for idx, cell in enumerate(row):
                    if isinstance(cell, (int, float)):
                        col_totals[idx] += float(cell)

                table.addElement(self._make_row(row))

            # Totals row
            total_row = [""] * len(headers)
            for idx, total in enumerate(col_totals):
                if total != 0:
                    total_row[idx] = total
            total_row[col_index["description"]] = "Monthly Total"

            table.addElement(self._make_row(total_row))
            doc.spreadsheet.addElement(table)

        doc.save(out_path)
        print(f"✅ Outgoings written: {out_path}")
        return out_path

    # ----------------------------------------------------------
    def write_incomings(self, transactions: List[Transaction], year: int) -> Path:
        headers = self._get_headers("incomings_columns", self.DEFAULT_INCOMINGS_HEADERS)
        out_path = self.output_dir / f"bookkeeping_incomings_{year}.ods"
        self.output_dir.mkdir(parents=True, exist_ok=True)

        doc, table = self._create_spreadsheet(f"Incomings {year}", headers)
        col_index = {h.lower(): i for i, h in enumerate(headers)}

        col_totals = [0.0] * len(headers)

        incomings = [
            txn
            for txn in transactions
            if txn.get_year() == year and txn.get_type() != "outflow"
        ]
        # Chronological order for the single-sheet incomings workbook
        incomings.sort(
            key=lambda t: (
                t.get_date_value() is None,
                t.get_date_value() or t.date_str,
                t.raw_description or "",
            )
        )

        for txn in incomings:
            mapped_col = (txn.get_mapped_column() or "Other Income").lower()
            mapped_idx = col_index.get(mapped_col, col_index.get("other income", len(headers) - 1))

            row = [""] * len(headers)
            row[col_index["date"]] = txn.date_str
            row[col_index["total"]] = txn.get_value()

            if 0 <= mapped_idx < len(row):
                row[mapped_idx] = txn.get_value()

            for idx, cell in enumerate(row):
                if isinstance(cell, (int, float)):
                    col_totals[idx] += float(cell)
            table.addElement(self._make_row(row))

        total_row = [""] * len(headers)
        for idx, total in enumerate(col_totals):
            if total != 0:
                total_row[idx] = total
        total_row[col_index["date"]] = "Totals"
        table.addElement(self._make_row(total_row))

        doc.save(out_path)
        print(f"✅ Incomings written: {out_path}")
        return out_path

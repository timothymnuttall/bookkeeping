#!/usr/bin/env python3
"""Export accounts-layer artefacts from SQLite to a multi-tab ODS workbook."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from odf.opendocument import OpenDocumentSpreadsheet
from odf.table import Table, TableRow, TableCell
from odf.text import P

# Living milestone checklist for the accounts pack (update as gateways pass).
DEFAULT_MILESTONES_2024: List[Dict[str, str]] = [
    {
        "id": "M1",
        "name": "Bank book (cash)",
        "artefact": "bookkeeping_incomings/outgoings ODS + transactions table",
        "status": "Done (draft journals)",
        "evidence": "SQLite transactions; cash ODS via main.py / --regen-from-db",
        "blockers": "Optional: lock year; tidy review-flagged journals",
    },
    {
        "id": "M2",
        "name": "Opening trial balance",
        "artefact": "opening_balances (from YE 2023 TB)",
        "status": "Done",
        "evidence": "Opening_TB tab in this workbook",
        "blockers": "",
    },
    {
        "id": "M3",
        "name": "Stock schedules",
        "artefact": "Closing stock ODS + YE stock journals",
        "status": "Done (draft journals)",
        "evidence": "Farming close €99,707; HIT close €22,841.20; ye-stock journals posted",
        "blockers": "",
    },
    {
        "id": "M4",
        "name": "Fixed assets",
        "artefact": "FA register / depreciation",
        "status": "Done (draft; provisional dep)",
        "evidence": "Additions from CAPITAL_PURCHASE; dep @ YE 2023 rates €208/€563/€0",
        "blockers": "Accountant to confirm dep rates / disposals",
    },
    {
        "id": "M5",
        "name": "Other BS leads",
        "artefact": "Debtors / creditors / loans at YE",
        "status": "Missing",
        "evidence": "",
        "blockers": "Need YE 2024 figures or waiver",
    },
    {
        "id": "M6",
        "name": "Draft trial balance",
        "artefact": "Period TB from openings + journals",
        "status": "Not started",
        "evidence": "",
        "blockers": "Needs M3–M5",
    },
    {
        "id": "M7",
        "name": "Accounts pack",
        "artefact": "P&L / Balance sheet",
        "status": "Not started",
        "evidence": "",
        "blockers": "After M6",
    },
    {
        "id": "M8",
        "name": "Form 11 / tax",
        "artefact": "Income tax submission",
        "status": "Later",
        "evidence": "",
        "blockers": "After M7",
    },
]


def _make_cell(value: Any, *, as_text: bool = False) -> TableCell:
    if value in ("", None):
        return TableCell()
    if as_text:
        cell = TableCell(valuetype="string")
        cell.addElement(P(text=str(value)))
        return cell
    if isinstance(value, (int, float)):
        return TableCell(valuetype="float", value=float(value))
    if isinstance(value, str):
        v = value.strip()
        try:
            return TableCell(valuetype="float", value=float(v))
        except ValueError:
            pass
    cell = TableCell(valuetype="string")
    cell.addElement(P(text=str(value)))
    return cell


def _make_row(cells: Sequence[Any], *, text_cols: Optional[set] = None) -> TableRow:
    row = TableRow()
    text_cols = text_cols or set()
    for i, val in enumerate(cells):
        row.addElement(_make_cell(val, as_text=(i in text_cols)))
    return row


def _cents_to_euros(cents: int) -> float:
    return round(int(cents or 0) / 100.0, 2)


def write_accounts_workbook(
    *,
    year: int,
    opening_lines: Sequence[Dict[str, Any]],
    output_path: Path,
    milestones: Optional[Sequence[Dict[str, str]]] = None,
    stock_rows: Optional[Sequence[Dict[str, Any]]] = None,
    fa_rows: Optional[Sequence[Dict[str, Any]]] = None,
) -> Path:
    """
    Write ``Accounts_{year}.ods`` with Milestones + Opening_TB
    (+ optional Stock_YE / FA_register).
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = OpenDocumentSpreadsheet()

    # --- Milestones ---
    ms_table = Table(name="Milestones")
    ms_table.addElement(
        _make_row(
            ["ID", "Milestone", "Accountant artefact", "Status", "Evidence", "Blockers"],
            text_cols={0, 1, 2, 3, 4, 5},
        )
    )
    rows = list(milestones) if milestones is not None else list(DEFAULT_MILESTONES_2024)
    if year != 2024 and milestones is None:
        rows = [
            {
                **m,
                "evidence": m.get("evidence", "").replace("2024", str(year)),
            }
            for m in DEFAULT_MILESTONES_2024
        ]
    for m in rows:
        ms_table.addElement(
            _make_row(
                [
                    m.get("id", ""),
                    m.get("name", ""),
                    m.get("artefact", ""),
                    m.get("status", ""),
                    m.get("evidence", ""),
                    m.get("blockers", ""),
                ],
                text_cols={0, 1, 2, 3, 4, 5},
            )
        )
    doc.spreadsheet.addElement(ms_table)

    # --- Opening TB ---
    tb = Table(name="Opening_TB")
    tb.addElement(
        _make_row(
            [
                "Account code",
                "Account name",
                "Debit €",
                "Credit €",
                "Notes",
            ],
            text_cols={0, 1, 2, 3, 4},
        )
    )
    debit_total = 0
    credit_total = 0
    for ln in opening_lines:
        dr = int(ln.get("debit_cents") or 0)
        cr = int(ln.get("credit_cents") or 0)
        debit_total += dr
        credit_total += cr
        tb.addElement(
            _make_row(
                [
                    ln.get("account_code", ""),
                    ln.get("account_name", ""),
                    _cents_to_euros(dr),
                    _cents_to_euros(cr),
                    ln.get("notes", ""),
                ],
                text_cols={0, 1, 4},
            )
        )
    tb.addElement(_make_row(["", "", "", "", ""], text_cols={0, 1, 2, 3, 4}))
    tb.addElement(
        _make_row(
            [
                "",
                "TOTAL",
                _cents_to_euros(debit_total),
                _cents_to_euros(credit_total),
                "Balanced" if debit_total == credit_total else "OUT OF BALANCE",
            ],
            text_cols={0, 1, 4},
        )
    )
    doc.spreadsheet.addElement(tb)

    # --- Stock YE (optional) ---
    if stock_rows:
        st = Table(name="Stock_YE")
        st.addElement(
            _make_row(
                [
                    "Line",
                    "Account",
                    "Opening €",
                    "Closing €",
                    "Movement €",
                ],
                text_cols={0, 1, 2, 3, 4},
            )
        )
        for r in stock_rows:
            st.addElement(
                _make_row(
                    [
                        r.get("label", ""),
                        r.get("account_code", ""),
                        float(r.get("open") or 0),
                        float(r.get("close") or 0),
                        float(r.get("movement") or 0),
                    ],
                    text_cols={0, 1},
                )
            )
        doc.spreadsheet.addElement(st)

    if fa_rows:
        fa = Table(name="FA_register")
        fa.addElement(
            _make_row(
                [
                    "Asset",
                    "Cost code",
                    "Open cost €",
                    "Additions €",
                    "Disposals €",
                    "Close cost €",
                    "Open accum €",
                    "Dep charge €",
                    "Close accum €",
                    "NBV €",
                    "Dep note",
                ],
                text_cols=set(range(11)),
            )
        )
        for r in fa_rows:
            fa.addElement(
                _make_row(
                    [
                        r.get("label", ""),
                        r.get("cost_code", ""),
                        float(r.get("open_cost") or 0),
                        float(r.get("additions") or 0),
                        float(r.get("disposals_cost") or 0),
                        float(r.get("close_cost") or 0),
                        float(r.get("open_accum") or 0),
                        float(r.get("dep_charge") or 0),
                        float(r.get("close_accum") or 0),
                        float(r.get("nbv") or 0),
                        r.get("dep_note", ""),
                    ],
                    text_cols={0, 1, 10},
                )
            )
        doc.spreadsheet.addElement(fa)

    doc.save(str(output_path))
    return output_path

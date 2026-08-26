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
        "evidence": "SQLite transactions; cash ODS; Journals tab (2024 pack only)",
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
        "status": "Done (draft)",
        "evidence": "Debtors €17,700 Neary; creditors €0; business loans €0 (completion)",
        "blockers": "Full farm sale/CGT journals later; 2200 loan-repayment coding review",
    },
    {
        "id": "M6",
        "name": "Draft trial balance",
        "artefact": "Period TB from openings + journals",
        "status": "Done (draft)",
        "evidence": "Draft_TB tab: openings + journal movements",
        "blockers": "Review 2200 loan-repayment coding; sale/CGT journals later",
    },
    {
        "id": "M7",
        "name": "Accounts pack",
        "artefact": "P&L / Balance sheet",
        "status": "Done (draft)",
        "evidence": "Profit_and_Loss + Balance_Sheet + Losses_CF; YE close + 2025 openings rolled",
        "blockers": "Suspense/2200/2300 review; sale/CGT; accountant sign-off",
    },
    {
        "id": "M8",
        "name": "Form 11 / tax",
        "artefact": "Income tax submission",
        "status": "Later",
        "evidence": "",
        "blockers": "After accountant review of draft 2024 pack",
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
    bs_rows: Optional[Sequence[Dict[str, Any]]] = None,
    journal_rows: Optional[Sequence[Dict[str, Any]]] = None,
    draft_tb_rows: Optional[Sequence[Dict[str, Any]]] = None,
    draft_tb_meta: Optional[Dict[str, Any]] = None,
    pnl_rows: Optional[Sequence[Dict[str, Any]]] = None,
    balance_sheet_rows: Optional[Sequence[Dict[str, Any]]] = None,
    losses_cf_rows: Optional[Sequence[Dict[str, Any]]] = None,
) -> Path:
    """
    Write ``Accounts_{year}.ods`` with Milestones + Opening_TB
    (+ optional Stock_YE / FA_register / BS_leads / Journals / Draft_TB /
    Profit_and_Loss / Balance_Sheet / Losses_CF).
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

    if bs_rows:
        bs = Table(name="BS_leads")
        bs.addElement(
            _make_row(
                ["Line", "Account", "Opening €", "Closing €", "Note"],
                text_cols={0, 1, 2, 3, 4},
            )
        )
        for r in bs_rows:
            bs.addElement(
                _make_row(
                    [
                        r.get("label", ""),
                        r.get("account_code", ""),
                        float(r.get("open") or 0),
                        float(r.get("close") or 0),
                        r.get("note", ""),
                    ],
                    text_cols={0, 1, 4},
                )
            )
        doc.spreadsheet.addElement(bs)

    if journal_rows is not None:
        jtab = Table(name="Journals")
        jtab.addElement(
            _make_row(
                [
                    "Date",
                    "Kind",
                    "Source",
                    "Narration",
                    "Status",
                    "Review",
                    "Line",
                    "Account",
                    "Account name",
                    "Debit €",
                    "Credit €",
                    "Memo",
                ],
                text_cols={0, 1, 2, 3, 4, 5, 6, 7, 8, 11},
            )
        )
        for r in journal_rows:
            jtab.addElement(
                _make_row(
                    [
                        r.get("entry_date", ""),
                        r.get("kind", ""),
                        r.get("source_uuid", ""),
                        r.get("narration", ""),
                        r.get("status", ""),
                        r.get("review_required", ""),
                        int(r.get("line_no") or 0),
                        r.get("account_code", ""),
                        r.get("account_name", ""),
                        float(r.get("debit") or 0),
                        float(r.get("credit") or 0),
                        r.get("memo", ""),
                    ],
                    text_cols={0, 1, 2, 3, 4, 5, 7, 8, 11},
                )
            )
        doc.spreadsheet.addElement(jtab)

    if draft_tb_rows is not None:
        dtb = Table(name="Draft_TB")
        dtb.addElement(
            _make_row(
                [
                    "Account code",
                    "Account name",
                    "Opening DR €",
                    "Opening CR €",
                    "Period DR €",
                    "Period CR €",
                    "Closing DR €",
                    "Closing CR €",
                ],
                text_cols={0, 1, 2, 3, 4, 5, 6, 7},
            )
        )
        for r in draft_tb_rows:
            dtb.addElement(
                _make_row(
                    [
                        r.get("account_code", ""),
                        r.get("account_name", ""),
                        float(r.get("opening_debit") or 0),
                        float(r.get("opening_credit") or 0),
                        float(r.get("period_debit") or 0),
                        float(r.get("period_credit") or 0),
                        float(r.get("closing_debit") or 0),
                        float(r.get("closing_credit") or 0),
                    ],
                    text_cols={0, 1},
                )
            )
        meta = draft_tb_meta or {}
        dtb.addElement(_make_row(["", "", "", "", "", "", "", ""], text_cols=set(range(8))))
        dtb.addElement(
            _make_row(
                [
                    "",
                    "TOTAL",
                    float(meta.get("opening_debit") or 0),
                    float(meta.get("opening_credit") or 0),
                    float(meta.get("period_debit") or 0),
                    float(meta.get("period_credit") or 0),
                    float(meta.get("closing_debit") or 0),
                    float(meta.get("closing_credit") or 0),
                ],
                text_cols={0, 1},
            )
        )
        bal_note = "Balanced" if meta.get("closing_balanced") else "OUT OF BALANCE"
        dtb.addElement(
            _make_row(
                ["", bal_note, "", "", "", "", "", ""],
                text_cols=set(range(8)),
            )
        )
        doc.spreadsheet.addElement(dtb)

    def _add_statement_table(name: str, stmt_rows: Sequence[Dict[str, Any]]) -> None:
        t = Table(name=name)
        t.addElement(
            _make_row(
                ["Section", "Label", "Amount €", "Account", "Note"],
                text_cols={0, 1, 2, 3, 4},
            )
        )
        for r in stmt_rows:
            amt = r.get("amount", "")
            if r.get("is_header") and amt == "":
                amt_cell: Any = ""
            elif amt == "" or amt is None:
                amt_cell = ""
            else:
                amt_cell = float(amt)
            t.addElement(
                _make_row(
                    [
                        r.get("section", ""),
                        r.get("label", ""),
                        amt_cell,
                        r.get("account_code", ""),
                        r.get("note", ""),
                    ],
                    text_cols={0, 1, 3, 4},
                )
            )
        doc.spreadsheet.addElement(t)

    if pnl_rows is not None:
        _add_statement_table("Profit_and_Loss", pnl_rows)
    if balance_sheet_rows is not None:
        _add_statement_table("Balance_Sheet", balance_sheet_rows)
    if losses_cf_rows is not None:
        _add_statement_table("Losses_CF", losses_cf_rows)

    doc.save(str(output_path))
    return output_path

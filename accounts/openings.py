#!/usr/bin/env python3
"""
Build opening_balances for an accounting period.

Preferred 2024 path: YE 2023 Trial Balance xlsx (BS closing = 1 Jan 2024 open).
Legacy fallback: BS lead schedules + stock schedule + suspense plug.
"""

from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from odf.opendocument import load
from odf.table import Table, TableCell, TableRow
from odf.text import P

try:
    from ..sqlite_writer import euros_to_cents
    from .stock_schedule import lower_of_cost_nrv_total
except (ImportError, ModuleNotFoundError):
    from sqlite_writer import euros_to_cents
    from accounts.stock_schedule import lower_of_cost_nrv_total

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

SUSPENSE_CODE = "9999"
STOCK_CODE = "1200"
STOCK_HIT_CODE = "1210"
DEBTORS_CODE = "1100"
CREDITORS_CODE = "2000"
ACCRUALS_CODE = "2010"
BANK_CODE = "1000"
INVESTMENTS_CODE = "1400"
LAND_CODE = "1520"
EQUIPMENT_CODE = "1500"
EQUIPMENT_ACCUM_CODE = "1509"
MOTOR_CODE = "1510"
MOTOR_ACCUM_CODE = "1519"
BUILDINGS_CODE = "1530"
BUILDINGS_ACCUM_CODE = "1539"
LOAN_TERM_CODE = "2210"
LOAN_MORTGAGE_CODE = "2220"
LOAN_CU_CODE = "2230"
CAPITAL_CODE = "3000"

# Extra ledger rows ensured on import (code, name, type, normal_balance)
OPENING_LEDGER_EXTRAS = [
    ("1210", "Horses in training stock", "ASSET", "DEBIT"),
    ("1509", "Accumulated depreciation - equipment", "ASSET", "CREDIT"),
    ("1519", "Accumulated depreciation - motor", "ASSET", "CREDIT"),
    ("1520", "Freehold land and residence", "ASSET", "DEBIT"),
    ("1530", "Farm buildings", "ASSET", "DEBIT"),
    ("1539", "Accumulated depreciation - farm buildings", "ASSET", "CREDIT"),
    ("2010", "Accruals", "LIABILITY", "CREDIT"),
    ("2210", "BOI term loan (land)", "LIABILITY", "CREDIT"),
    ("2220", "BOI mortgage (house)", "LIABILITY", "CREDIT"),
    ("2230", "Credit Union loan", "LIABILITY", "CREDIT"),
]


@dataclass(frozen=True)
class OpeningBalanceLine:
    account_code: str
    debit_cents: int = 0
    credit_cents: int = 0
    notes: str = ""

    def __post_init__(self) -> None:
        if self.debit_cents and self.credit_cents:
            raise ValueError("opening line cannot be both debit and credit")
        if self.debit_cents < 0 or self.credit_cents < 0:
            raise ValueError("cents must be >= 0")


def _dr(code: str, euros: float, notes: str) -> OpeningBalanceLine:
    return OpeningBalanceLine(code, debit_cents=euros_to_cents(euros), notes=notes)


def _cr(code: str, euros: float, notes: str) -> OpeningBalanceLine:
    return OpeningBalanceLine(code, credit_cents=euros_to_cents(euros), notes=notes)


def totals(lines: Sequence[OpeningBalanceLine]) -> Tuple[int, int]:
    return (
        sum(ln.debit_cents for ln in lines),
        sum(ln.credit_cents for ln in lines),
    )


def balance_with_suspense_plug(
    lines: Sequence[OpeningBalanceLine],
) -> List[OpeningBalanceLine]:
    out = list(lines)
    debits, credits = totals(out)
    diff = debits - credits
    if diff == 0:
        return out
    note = (
        "PROVISIONAL plug for missing opening bank / loans / capital "
        "(replace when figures known)"
    )
    if diff > 0:
        out.append(OpeningBalanceLine(SUSPENSE_CODE, credit_cents=diff, notes=note))
    else:
        out.append(OpeningBalanceLine(SUSPENSE_CODE, debit_cents=-diff, notes=note))
    return out


def balance_with_capital(
    lines: Sequence[OpeningBalanceLine],
    *,
    notes: str,
) -> List[OpeningBalanceLine]:
    """Plug residual to owner capital (normal for a complete BS)."""
    out = list(lines)
    debits, credits = totals(out)
    diff = debits - credits
    if diff == 0:
        return out
    if diff > 0:
        out.append(_cr(CAPITAL_CODE, diff / 100.0, notes))
    else:
        out.append(_dr(CAPITAL_CODE, (-diff) / 100.0, notes))
    return out


# ---------------------------------------------------------------------------
# YE 2023 Trial Balance xlsx (preferred)
# ---------------------------------------------------------------------------


def _xlsx_sheet1_rows(path: Path) -> Dict[int, Dict[str, str]]:
    """Return {row_num: {col_letter: value}} for first worksheet."""
    with zipfile.ZipFile(path) as zf:
        ss: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.parse(zf.open("xl/sharedStrings.xml")).getroot()
            for si in root.findall("m:si", NS):
                texts = [
                    (t.text or "")
                    for t in si.iter(
                        "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
                    )
                ]
                ss.append("".join(texts))

        # Prefer sheet named via workbook; fall back to sheet1.xml
        sheet_path = "xl/worksheets/sheet1.xml"
        root = ET.parse(zf.open(sheet_path)).getroot()
        rows: Dict[int, Dict[str, str]] = {}
        for c in root.findall(".//m:c", NS):
            ref = c.get("r")
            if not ref:
                continue
            col = "".join(x for x in ref if x.isalpha())
            row = int("".join(x for x in ref if x.isdigit()))
            v = c.find("m:v", NS)
            if v is None or v.text is None:
                val = ""
            elif c.get("t") == "s":
                val = ss[int(v.text)]
            else:
                val = v.text
            rows.setdefault(row, {})[col] = val
        return rows


def _row_desc_dr_cr(row: Dict[str, str]) -> Tuple[str, Optional[float], Optional[float]]:
    desc = (row.get("A") or "").strip()
    dr = _parse_amount(row.get("C") or "")
    cr = _parse_amount(row.get("D") or "")
    return desc, dr, cr


def _parse_amount(raw: str) -> Optional[float]:
    s = (raw or "").strip().replace(",", "")
    if not s or s in {"-", "—"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def lines_from_2023_trial_balance(xlsx_path: Path) -> List[OpeningBalanceLine]:
    """
    Map YE 2023 TB *balance sheet* closings to 1 Jan 2024 openings.

    P&L lines are ignored. Accumulated depreciation = b/f + charge − disposals.
    Stock farming uses TB figure (confirmed €138,727). Capital plugs to net assets.
    """
    rows = _xlsx_sheet1_rows(Path(xlsx_path))
    note = "YE 2023 Trial Balance closing → 1 Jan 2024 opening"
    by_desc: Dict[str, Tuple[Optional[float], Optional[float]]] = {}
    for rnum in sorted(rows):
        desc, dr, cr = _row_desc_dr_cr(rows[rnum])
        if not desc:
            continue
        by_desc[desc.lower()] = (dr, cr)

    def need(label: str) -> Tuple[Optional[float], Optional[float]]:
        key = label.lower()
        if key not in by_desc:
            raise KeyError(f"TB missing row {label!r}")
        return by_desc[key]

    lines: List[OpeningBalanceLine] = []

    land_dr, _ = need("Land and residence freehold at cost")
    lines.append(_dr(LAND_CODE, land_dr or 0.0, f"{note}; land at cost"))

    bld_dr, _ = need("Farm buildings at cost")
    lines.append(_dr(BUILDINGS_CODE, bld_dr or 0.0, f"{note}; farm buildings at cost"))
    _, bld_accum_bf = need("Farm buildings accumulated depreciation b/f")
    _, bld_chg = need("Farm buildings depreciation charge for year")
    bld_accum = (bld_accum_bf or 0.0) + (bld_chg or 0.0)
    if bld_accum:
        lines.append(_cr(BUILDINGS_ACCUM_CODE, bld_accum, f"{note}; buildings accum. dep."))

    eq_dr, _ = need("Equipment at cost")
    lines.append(_dr(EQUIPMENT_CODE, eq_dr or 0.0, f"{note}; equipment at cost"))
    _, eq_bf = need("Equipment accumulated depreciation b/f")
    _, eq_chg = need("Equipment depreciation charge for year")
    eq_accum = (eq_bf or 0.0) + (eq_chg or 0.0)
    if eq_accum:
        lines.append(_cr(EQUIPMENT_ACCUM_CODE, eq_accum, f"{note}; equipment accum. dep."))

    mv_dr, _ = need("Motor Vehicles at cost")
    lines.append(_dr(MOTOR_CODE, mv_dr or 0.0, f"{note}; motor at cost"))
    _, mv_disp = need("Motor vehicles depreciation on disposals")
    _, mv_bf = need("Motor vehicles accumulated depreciation b/f")
    _, mv_chg = need("Motor vehicles depreciation charge for year")
    mv_accum = (mv_bf or 0.0) + (mv_chg or 0.0) - (mv_disp or 0.0)
    if mv_accum:
        lines.append(_cr(MOTOR_ACCUM_CODE, mv_accum, f"{note}; motor accum. dep."))

    stock_dr, _ = need("Closing stock (Horse Farming)")
    lines.append(
        _dr(
            STOCK_CODE,
            stock_dr or 0.0,
            f"{note}; horse farming stock (TB figure, Tim confirmed)",
        )
    )
    hit_dr, _ = need("Closing stock (Horses in Training)")
    if hit_dr:
        lines.append(_dr(STOCK_HIT_CODE, hit_dr, f"{note}; horses in training stock"))

    debt_dr, _ = need("Debtors")
    if debt_dr:
        lines.append(_dr(DEBTORS_CODE, debt_dr, f"{note}; debtors"))

    bank_dr, _ = need("BOI current account")
    if bank_dr:
        lines.append(_dr(BANK_CODE, bank_dr, f"{note}; BOI current account"))

    pb_dr, _ = need("Prize Bonds")
    if pb_dr:
        lines.append(_dr(INVESTMENTS_CODE, pb_dr, f"{note}; prize bonds"))

    _, term_cr = need("BOI term loan account re purchase of land")
    if term_cr:
        lines.append(_cr(LOAN_TERM_CODE, term_cr, f"{note}; BOI term loan (land)"))
    _, mort_cr = need("BOI mortgage account re purchase of house")
    if mort_cr:
        lines.append(_cr(LOAN_MORTGAGE_CODE, mort_cr, f"{note}; BOI mortgage"))
    _, cu_cr = need("Credit Union Loan")
    if cu_cr:
        lines.append(_cr(LOAN_CU_CODE, cu_cr, f"{note}; Credit Union loan"))

    _, cred_cr = need("Creditors")
    if cred_cr:
        lines.append(_cr(CREDITORS_CODE, cred_cr, f"{note}; creditors"))

    acc_cr = None
    for k, (_d, c) in by_desc.items():
        if k.startswith("accruals"):
            acc_cr = c
            break
    if acc_cr:
        lines.append(_cr(ACCRUALS_CODE, acc_cr, f"{note}; accruals"))

    return balance_with_capital(
        lines,
        notes=f"{note}; closing capital / net assets balancing figure",
    )


# ---------------------------------------------------------------------------
# Legacy lead-schedule path (kept for reference / fallback)
# ---------------------------------------------------------------------------


def _cell_text(cell: TableCell) -> str:
    texts: List[str] = []
    for p_el in cell.getElementsByType(P):
        if p_el.firstChild and hasattr(p_el.firstChild, "data"):
            texts.append(str(p_el.firstChild.data))
    if texts:
        return " ".join(texts).strip()
    val = cell.getAttribute("value")
    return str(val).strip() if val is not None else ""


def _sheet_rows(doc, name: str) -> List[List[str]]:
    for table in doc.spreadsheet.getElementsByType(Table):
        if table.getAttribute("name") != name:
            continue
        out: List[List[str]] = []
        for row in table.getElementsByType(TableRow):
            cells = [_cell_text(c) for c in row.getElementsByType(TableCell)]
            if any(cells):
                out.append(cells)
        return out
    return []


def _amounts(cells: List[str]) -> List[float]:
    out: List[float] = []
    for c in cells:
        amt = _parse_amount(c)
        if amt is not None:
            out.append(amt)
    return out


def _desc(cells: List[str]) -> str:
    for c in cells:
        if c and _parse_amount(c) is None:
            return c.strip()
    return ""


def lines_from_2023_bs_leads(ods_path: Path) -> List[OpeningBalanceLine]:
    """Legacy FA NBV + debtors + creditors from lead schedules."""
    doc = load(str(ods_path))
    note = "YE 2023 BS lead; provisional opening for 2024"
    lines: List[OpeningBalanceLine] = []

    fa = _sheet_rows(doc, "Fixed Assets")
    for cells in fa:
        amts = _amounts(cells)
        if len(amts) >= 2 and abs(amts[0] - 209463.25) < 0.01 and abs(amts[1] - 209463.25) < 0.01:
            lines.append(_dr(LAND_CODE, amts[1], f"{note}; freehold land & residence NBV"))
            break

    for cells in fa:
        amts = _amounts(cells)
        d = _desc(cells)
        if d:
            continue
        if len(amts) >= 5 and abs(amts[0] - 4525) < 0.01:
            lines.append(_dr(EQUIPMENT_CODE, amts[-1], f"{note}; equipment NBV"))
        elif len(amts) >= 5 and abs(amts[0] - 12700) < 0.01:
            lines.append(_dr(MOTOR_CODE, amts[-1], f"{note}; motor vehicles NBV"))

    debt_total = 0.0
    for cells in _sheet_rows(doc, "Debtors"):
        amts = _amounts(cells)
        d = _desc(cells).lower()
        if not d or d in {"horse sales", "2023", "2022"}:
            continue
        if not amts:
            continue
        if all(abs(a - int(a)) < 1e-9 and 2000 <= a <= 2100 for a in amts):
            continue
        pick = next(
            (a for a in amts if not (2000 <= a <= 2100 and abs(a - int(a)) < 1e-9)),
            amts[0],
        )
        debt_total += pick
    if debt_total:
        lines.append(_dr(DEBTORS_CODE, debt_total, f"{note}; trade debtors"))

    for cells in _sheet_rows(doc, "Creditors"):
        amts = _amounts(cells)
        d = _desc(cells)
        if d:
            continue
        if amts and abs(amts[0] - 1557) < 0.01:
            lines.append(_cr(CREDITORS_CODE, amts[0], f"{note}; trade creditors"))
            break

    return lines


def lines_from_stock_schedule(
    ods_path: Path,
    *,
    opening_sheet_year: int,
) -> List[OpeningBalanceLine]:
    total, how = lower_of_cost_nrv_total(ods_path, opening_sheet_year)
    if total <= 0:
        return []
    return [
        _dr(
            STOCK_CODE,
            total,
            f"stock sheet {opening_sheet_year}; {how}; lower of cost & NRV",
        )
    ]


def build_2024_provisional_openings(
    *,
    bs_leads_ods: Path,
    stock_ods: Path,
) -> List[OpeningBalanceLine]:
    """Legacy path with suspense plug."""
    lines: List[OpeningBalanceLine] = []
    lines.extend(lines_from_2023_bs_leads(bs_leads_ods))
    lines.extend(lines_from_stock_schedule(stock_ods, opening_sheet_year=2023))
    return balance_with_suspense_plug(lines)


def build_2024_openings_from_tb(tb_xlsx: Path) -> List[OpeningBalanceLine]:
    """Preferred: YE 2023 Trial Balance → balanced openings (no suspense)."""
    return lines_from_2023_trial_balance(tb_xlsx)

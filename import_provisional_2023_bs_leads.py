#!/usr/bin/env python3
"""
Import provisional YE 2023 figures from Balance Sheet Lead Schedules.

This workbook is lead schedules (FA, stock, debtors, creditors) — not a full
trial balance. It lacks cash, loans, and capital, so it must NOT seed
``opening_balances`` for 2025. Store as replaceable ``provisional_inputs``
(source year 2023) until 2024 signed accounts arrive.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from odf.opendocument import load
from odf.table import Table, TableCell, TableRow
from odf.text import P

try:
    from .sqlite_writer import SQLiteWriter, euros_to_cents
except (ImportError, ModuleNotFoundError):
    from sqlite_writer import SQLiteWriter, euros_to_cents


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _cell_text(cell: TableCell) -> str:
    texts: List[str] = []
    for p_el in cell.getElementsByType(P):
        if p_el.firstChild and hasattr(p_el.firstChild, "data"):
            texts.append(str(p_el.firstChild.data))
    if texts:
        return " ".join(texts).strip()
    val = cell.getAttribute("value")
    return str(val).strip() if val is not None else ""


def _parse_amount(raw: str) -> Optional[float]:
    s = (raw or "").strip().replace(",", "")
    if not s or s in {"-", "—"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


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


def ensure_provisional_table(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS provisional_inputs (
            id                  INTEGER PRIMARY KEY,
            period_id           INTEGER,
            input_kind          TEXT NOT NULL,
            reference           TEXT,
            amount_cents        INTEGER,
            notes               TEXT,
            source_document     TEXT NOT NULL,
            source_year         INTEGER,
            provisional         INTEGER NOT NULL DEFAULT 1,
            created_at          TEXT NOT NULL
        );
        """
    )
    conn.commit()


def _extract_fixed_assets(rows: List[List[str]]) -> List[Tuple[str, str, int, str]]:
    """Pull cost / accum. dep. / NBV category totals from Fixed Assets sheet."""
    extracted: List[Tuple[str, str, int, str]] = []
    note = "YE 2023 BS lead schedule; provisional until 2024 signed accounts"

    # Land remaining cost / NBV after disposal (row containing 209463.25 twice)
    for cells in rows:
        amts = _amounts(cells)
        if len(amts) >= 2 and abs(amts[0] - 209463.25) < 0.01 and abs(amts[1] - 209463.25) < 0.01:
            extracted.append(("FA_COST", "freehold_land_residence", euros_to_cents(amts[0]), note))
            extracted.append(("FA_NBV", "freehold_land_residence", euros_to_cents(amts[1]), note))
            break

    # Farm buildings total: cost 15000, accum 15000, NBV 0
    for cells in rows:
        d = _desc(cells).lower()
        if "farm buildings at ballinree" not in d:
            continue
        amts = _amounts(cells)
        if len(amts) >= 2:
            extracted.append(("FA_COST", "farm_buildings", euros_to_cents(amts[0]), note))
            extracted.append(("FA_ACCUM_DEP", "farm_buildings", euros_to_cents(amts[1]), note))
            nbv = amts[-1] if len(amts) >= 3 else max(0.0, amts[0] - amts[1])
            extracted.append(("FA_NBV", "farm_buildings", euros_to_cents(nbv), note))
        break

    # Equipment / motor category totals (description blank, first amt matches known totals)
    for cells in rows:
        amts = _amounts(cells)
        d = _desc(cells)
        if d:
            continue
        if len(amts) >= 5 and abs(amts[0] - 4525) < 0.01:
            extracted.append(("FA_COST", "equipment", euros_to_cents(amts[0]), note))
            extracted.append(("FA_ACCUM_DEP", "equipment", euros_to_cents(amts[2]), note))
            extracted.append(("FA_DEP_CHARGE", "equipment_2023", euros_to_cents(amts[4]), note))
            extracted.append(("FA_NBV", "equipment", euros_to_cents(amts[-1]), note))
        elif len(amts) >= 5 and abs(amts[0] - 12700) < 0.01:
            extracted.append(("FA_COST", "motor_vehicles", euros_to_cents(amts[0]), note))
            extracted.append(("FA_ACCUM_DEP", "motor_vehicles", euros_to_cents(amts[2]), note))
            extracted.append(("FA_DEP_CHARGE", "motor_vehicles_2023", euros_to_cents(amts[4]), note))
            extracted.append(("FA_NBV", "motor_vehicles", euros_to_cents(amts[-1]), note))

    # Land disposal cost
    for cells in rows:
        d = _desc(cells).lower()
        if "disposal of 15.83" in d:
            amts = _amounts(cells)
            if amts:
                extracted.append(
                    (
                        "FA_DISPOSAL_COST",
                        "land_15_83_acres",
                        euros_to_cents(abs(amts[0])),
                        note + "; cost removed from freehold",
                    )
                )
            break

    return extracted


def _extract_fa_disposals(rows: List[List[str]]) -> List[Tuple[str, str, int, str]]:
    extracted: List[Tuple[str, str, int, str]] = []
    note = "YE 2023 FA Additions & Disposals lead; provisional"
    for cells in rows:
        d = _desc(cells).lower()
        if "sale of 15.83" not in d:
            continue
        amts = _amounts(cells)
        # cost, proceeds, profit/(loss)
        if len(amts) >= 3:
            extracted.append(("FA_DISPOSAL_COST", "land_sale_quirke", euros_to_cents(amts[0]), note))
            extracted.append(("FA_DISPOSAL_PROCEEDS", "land_sale_quirke", euros_to_cents(amts[1]), note))
            extracted.append(("FA_DISPOSAL_PROFIT", "land_sale_quirke", euros_to_cents(amts[2]), note))
        break
    return extracted


def _extract_farming_stock(rows: List[List[str]]) -> List[Tuple[str, str, int, str]]:
    """Net carrying total is the lower of the two year-end aggregates near the foot."""
    note = (
        "YE 2023 Farming Stock lead (net after stock provision); "
        "prefer Closing Stock Schedule for 2024/2025 openings"
    )
    # Prefer explicit foot totals: 138727 (pre-provision?) and 135821 (net)
    candidates: List[float] = []
    for cells in rows:
        amts = _amounts(cells)
        if not amts:
            continue
        # footer-style rows with little description
        d = _desc(cells)
        if d and "provision" not in d.lower():
            continue
        for a in amts:
            if a > 100000:
                candidates.append(a)
    if not candidates:
        return []
    # Known pattern: 138727 then 135821 — take net (min of large totals near end)
    net = min(candidates[-2:]) if len(candidates) >= 2 else candidates[-1]
    return [("STOCK_YE", "farming_stock_closing_2023", euros_to_cents(net), note)]


def _extract_hit_stock(rows: List[List[str]]) -> List[Tuple[str, str, int, str]]:
    note = "YE 2023 Horses in Training Stock lead; provisional"
    for cells in rows:
        amts = _amounts(cells)
        d = _desc(cells)
        if d:
            continue
        if len(amts) >= 2 and abs(amts[0] - 25000) < 0.01:
            return [
                ("STOCK_YE", "horses_in_training_closing_2023", euros_to_cents(amts[0]), note)
            ]
    # fallback: first large total after header
    for cells in rows[1:]:
        amts = _amounts(cells)
        d = _desc(cells)
        if not d and amts and amts[0] >= 10000:
            return [("STOCK_YE", "horses_in_training_closing_2023", euros_to_cents(amts[0]), note)]
    return []


def _extract_debtors(rows: List[List[str]]) -> List[Tuple[str, str, int, str]]:
    note = "YE 2023 Debtors lead; provisional (not YE 2024/2025)"
    total = 0.0
    found = False
    for cells in rows:
        amts = _amounts(cells)
        d = _desc(cells).lower()
        # Need a real line description; skip year headers / section titles / blank rows
        if not d or d in {"horse sales", "2023", "2022"}:
            continue
        if not amts:
            continue
        # Year labels sometimes parse as amounts (2023/2022); ignore those-only rows
        if all(abs(a - int(a)) < 1e-9 and 2000 <= a <= 2100 for a in amts):
            continue
        # Prefer non-year amounts: first value that is not a calendar year
        pick = next((a for a in amts if not (2000 <= a <= 2100 and abs(a - int(a)) < 1e-9)), amts[0])
        total += pick
        found = True
    if not found:
        return []
    return [("DEBTORS_YE", "trade_debtors_closing_2023", euros_to_cents(total), note)]


def _extract_creditors(rows: List[List[str]]) -> List[Tuple[str, str, int, str]]:
    note = "YE 2023 Creditors lead; provisional (not YE 2024/2025)"
    for cells in rows:
        amts = _amounts(cells)
        d = _desc(cells)
        if d:
            continue
        if amts and abs(amts[0] - 1557) < 0.01:
            return [("CREDITORS_YE", "trade_creditors_closing_2023", euros_to_cents(amts[0]), note)]
    # fallback: blank-desc row whose first amount is small liability total
    for cells in reversed(rows):
        amts = _amounts(cells)
        d = _desc(cells)
        if not d and amts and 0 < amts[0] < 100000:
            return [("CREDITORS_YE", "trade_creditors_closing_2023", euros_to_cents(amts[0]), note)]
    return []


def import_2023_bs_leads(
    store: SQLiteWriter,
    ods_path: Path,
    *,
    target_year: int = 2025,
) -> dict:
    ods_path = Path(ods_path)
    doc = load(str(ods_path))
    source_name = ods_path.name
    period_id = store.ensure_accounting_period(target_year)
    ensure_provisional_table(store.conn)

    extracted: List[Tuple[str, str, Optional[int], str]] = []
    extracted.extend(_extract_fixed_assets(_sheet_rows(doc, "Fixed Assets")))
    extracted.extend(_extract_fa_disposals(_sheet_rows(doc, "FA Additions & Disposals")))
    extracted.extend(_extract_farming_stock(_sheet_rows(doc, "Farming Stock")))
    extracted.extend(_extract_hit_stock(_sheet_rows(doc, "Horses in Training Stock")))
    extracted.extend(_extract_debtors(_sheet_rows(doc, "Debtors")))
    extracted.extend(_extract_creditors(_sheet_rows(doc, "Creditors")))

    # Explicit gap marker — do not pretend this is a TB
    extracted.append(
        (
            "BS_GAP",
            "missing_cash_loans_capital",
            None,
            "Lead schedules only: no bank, borrowings, or capital account — "
            "cannot seed opening_balances / balanced TB",
        )
    )

    cur = store.conn.cursor()
    cur.execute("BEGIN;")
    try:
        cur.execute(
            """
            DELETE FROM provisional_inputs
            WHERE period_id = ? AND source_document = ?
            """,
            (period_id, source_name),
        )
        now = _utcnow()
        for kind, reference, amount_cents, notes in extracted:
            cur.execute(
                """
                INSERT INTO provisional_inputs (
                    period_id, input_kind, reference, amount_cents,
                    notes, source_document, source_year, provisional, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    period_id,
                    kind,
                    reference,
                    amount_cents,
                    notes,
                    source_name,
                    2023,
                    now,
                ),
            )
        store.conn.commit()
    except Exception:
        store.conn.rollback()
        raise

    return {
        "period_id": period_id,
        "source": source_name,
        "rows": len(extracted),
        "kinds": sorted({k for k, _, _, _ in extracted}),
        "amounts": [
            (k, r, a) for k, r, a, _ in extracted if a is not None
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Import provisional YE 2023 BS lead schedules (not an opening TB)"
    )
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument(
        "--ods",
        type=Path,
        default=Path(
            "/home/tim/development/accounts/2025/collateral/"
            "Balance Sheet Lead Schedules.xlsx.ods"
        ),
    )
    ap.add_argument("--year", type=int, default=2025)
    args = ap.parse_args()

    store = SQLiteWriter(args.db)
    try:
        stats = import_2023_bs_leads(store, args.ods, target_year=args.year)
        print(
            f"✅ BS leads import: {stats['rows']} rows from {stats['source']} "
            f"kinds={stats['kinds']} (NOT an opening TB; opening_balances untouched)"
        )
        for kind, ref, cents in stats["amounts"]:
            euros = (cents or 0) / 100.0
            print(f"   {kind:22} {ref:36} {euros:>12,.2f}")
    finally:
        store.close()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Import provisional working notes from the 2023 Income Tax Submission ODS.

This file is NOT a trial balance / signed accounts pack. It supplies:
  - tax loss and capital-allowance carry-forwards into 2024
  - capital-allowances asset cost clues (provisional FA seed)

Do not treat these as file-ready 2025 opening balances.
"""

from __future__ import annotations

import argparse
import re
import uuid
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


def import_2023_tax_submission(
    store: SQLiteWriter,
    ods_path: Path,
    *,
    target_year: int = 2025,
) -> dict:
    """
    Load provisional tax C/F and FA cost clues for ``target_year`` period.
    Replaces prior rows from the same source document for that period.
    """
    ods_path = Path(ods_path)
    doc = load(str(ods_path))
    source_name = ods_path.name
    period_id = store.ensure_accounting_period(target_year)
    ensure_provisional_table(store.conn)

    rows_farm = _sheet_rows(doc, "IT Comp Farming")
    rows_ca = _sheet_rows(doc, "Capital Allowances")
    rows_hit = _sheet_rows(doc, "IT Comp Horses in Training")

    extracted: List[Tuple[str, str, Optional[int], str]] = []
    # kind, reference, amount_cents, notes

    def find_label_amount(rows: List[List[str]], label_substr: str) -> Optional[float]:
        needle = label_substr.lower()
        for cells in rows:
            joined = " ".join(cells).lower()
            if needle in joined:
                # prefer last numeric-looking cell
                for cell in reversed(cells):
                    amt = _parse_amount(cell)
                    if amt is not None:
                        return amt
        return None

    loss_cf = find_label_amount(rows_farm, "Losses C/F to 2024")
    ca_cf = find_label_amount(rows_farm, "Capital Allowances C/F to 2024")
    if loss_cf is not None:
        extracted.append(
            (
                "TAX_LOSS_CF",
                "farming_losses_cf_to_2024",
                euros_to_cents(abs(loss_cf)) * (-1 if loss_cf < 0 else 1),
                "From IT Comp Farming; provisional until 2024 accounts supersede",
            )
        )
    if ca_cf is not None:
        extracted.append(
            (
                "CA_CF",
                "capital_allowances_cf_to_2024",
                euros_to_cents(abs(ca_cf)) * (-1 if ca_cf < 0 else 1),
                "From IT Comp Farming; provisional until 2024 accounts supersede",
            )
        )

    hit_close = find_label_amount(rows_hit, "Closing Stock")
    if hit_close is not None:
        extracted.append(
            (
                "STOCK_NOTE",
                "horses_in_training_closing_2023",
                euros_to_cents(hit_close),
                "2023 tax comp only; prefer Closing Stock Schedule 31.12.2025.ods for 2024/2025",
            )
        )

    # Capital allowance cost rows (Description + Cost in col index 2 typically)
    for cells in rows_ca:
        desc = (cells[0] or "").strip()
        if not desc or desc.lower() in {"description", "personal element"}:
            continue
        # Cost often column index 2
        cost = None
        if len(cells) > 2:
            cost = _parse_amount(cells[2])
        if cost is None:
            continue
        if cost <= 0:
            continue
        year_hint = (cells[1] or "").strip() if len(cells) > 1 else ""
        ref = re.sub(r"\s+", "_", desc.lower())
        if year_hint:
            ref = f"{ref}_{year_hint}"
        extracted.append(
            (
                "FA_COST_CLUE",
                ref[:120],
                euros_to_cents(cost),
                f"Capital Allowances sheet cost for {desc!r}; not a full FA register",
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
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Import provisional 2023 tax submission notes")
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument(
        "--ods",
        type=Path,
        default=Path(
            "/home/tim/development/accounts/2025/collateral/"
            "Income Tax Submission 2023.xlsx.ods"
        ),
    )
    ap.add_argument("--year", type=int, default=2025)
    args = ap.parse_args()

    store = SQLiteWriter(args.db)
    try:
        stats = import_2023_tax_submission(store, args.ods, target_year=args.year)
        print(
            f"✅ Provisional import: {stats['rows']} rows from {stats['source']} "
            f"kinds={stats['kinds']} (NOT an opening TB)"
        )
    finally:
        store.close()


if __name__ == "__main__":
    main()

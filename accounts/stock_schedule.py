#!/usr/bin/env python3
"""Read Closing Stock Schedule ODS (lower of cost & NRV carrying values)."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

from odf.opendocument import load
from odf.table import Table, TableCell, TableRow
from odf.text import P


def _cell_display(cell: TableCell) -> str:
    texts: List[str] = []
    for p_el in cell.getElementsByType(P):
        if p_el.firstChild and hasattr(p_el.firstChild, "data"):
            texts.append(str(p_el.firstChild.data))
    if texts:
        return " ".join(texts).strip()
    val = cell.getAttribute("value")
    return str(val).strip() if val is not None else ""


def expand_row(row: TableRow, *, max_repeat: int = 40) -> List[str]:
    """Expand ODS cells honouring number-columns-repeated."""
    out: List[str] = []
    for cell in row.getElementsByType(TableCell):
        display = _cell_display(cell)
        repeat_raw = cell.getAttribute("numbercolumnsrepeated")
        n = int(repeat_raw) if repeat_raw else 1
        n = max(1, min(n, max_repeat))
        out.extend([display] * n)
    return out


def _parse_amount(raw: str) -> Optional[float]:
    s = (raw or "").strip().replace(",", "")
    if not s or s in {"-", "—"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _sheet_rows(ods_path: Path, sheet_name: str) -> List[List[str]]:
    doc = load(str(ods_path))
    for table in doc.spreadsheet.getElementsByType(Table):
        if table.getAttribute("name") != sheet_name:
            continue
        return [expand_row(r) for r in table.getElementsByType(TableRow)]
    raise KeyError(f"sheet {sheet_name!r} not found in {ods_path}")


def lower_of_cost_nrv_total(
    ods_path: Path,
    sheet_year: int,
) -> Tuple[float, str]:
    """
    Return (total_euros, notes) for the sheet's ``31/12/{year}`` column
    (labelled Lower of Cost & NRV).

    Prefers the footer total in that column; falls back to summing animal lines
    (including Pony Teaser).
    """
    sheet_name = str(sheet_year)
    rows = _sheet_rows(Path(ods_path), sheet_name)
    if len(rows) < 4:
        raise ValueError(f"sheet {sheet_name} too short")

    target = f"31/12/{sheet_year}"
    hdr = rows[2]
    try:
        col = hdr.index(target)
    except ValueError as exc:
        raise ValueError(
            f"sheet {sheet_name}: no column {target!r} in header row"
        ) from exc

    # Footer: blank description, numeric in target column
    for cells in reversed(rows):
        desc = (cells[0] if cells else "").strip()
        if desc:
            continue
        if col >= len(cells):
            continue
        amt = _parse_amount(cells[col])
        if amt is not None and amt > 0:
            return (
                amt,
                f"footer {target} lower of cost & NRV on sheet {sheet_name}",
            )

    skip_exact = {
        "brood mares",
        "foals",
        "yearlings",
        "description",
        "four year olds",
        "three year olds",
        "two year olds",
        "two year oldss",
        "five year olds",
        "six year olds",
        "nine year old fillies",
    }
    total = 0.0
    counted = 0
    for cells in rows[4:]:
        if not cells:
            continue
        desc = (cells[0] or "").strip()
        if not desc:
            continue
        low = desc.lower()
        if low in skip_exact or "year old" in low:
            continue
        if col >= len(cells):
            continue
        amt = _parse_amount(cells[col])
        if amt is None:
            continue
        total += amt
        counted += 1

    return (
        total,
        f"sum of {counted} lines on sheet {sheet_name} column {target}",
    )

#!/usr/bin/env python3
"""Read Closing Stock Schedule ODS (lower of cost & NRV carrying values)."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

from odf.opendocument import load
from odf.table import Table, TableCell, TableRow
from odf.text import P


def _cell_display(cell: TableCell) -> str:
    """Collect visible text, including after LibreOffice ``<text:s/>`` nodes."""
    texts: List[str] = []

    def walk(node) -> None:
        data = getattr(node, "data", None)
        if data:
            texts.append(str(data))
        for child in getattr(node, "childNodes", []) or []:
            walk(child)

    for p_el in cell.getElementsByType(P):
        walk(p_el)
    if texts:
        return "".join(texts).strip()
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


def footer_total_from_column(
    rows: List[List[str]],
    col: int,
) -> Optional[float]:
    """
    Stock schedule footers are blank-description rows under the animal lines:
    total, then often a YoY delta on the next blank row.

    Take the **largest positive** amount in the contiguous trailing
    blank-description block so a positive delta does not win over the total.
    """
    trailing: List[float] = []
    for cells in reversed(rows):
        desc = (cells[0] if cells else "").strip()
        if desc:
            break
        if col >= len(cells):
            continue
        amt = _parse_amount(cells[col])
        if amt is None:
            continue
        trailing.append(amt)
    positives = [a for a in trailing if a > 0]
    if not positives:
        return None
    return max(positives)


def lower_of_cost_nrv_total(
    ods_path: Path,
    sheet_year: int,
) -> Tuple[float, str]:
    """
    Return (total_euros, notes) for the sheet's ``31/12/{year}`` column
    (labelled Lower of Cost & NRV).

    Prefers the footer total in that column (above any YoY delta); falls back
    to summing animal lines (including Pony Teaser).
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

    footer = footer_total_from_column(rows, col)
    if footer is not None:
        return (
            footer,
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

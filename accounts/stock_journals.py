#!/usr/bin/env python3
"""Year-end stock movement journals (opening → closing)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import List, Optional, Sequence

try:
    from ..sqlite_writer import euros_to_cents
    from .journal import JournalEntry, JournalLine
    from .openings import STOCK_CODE, STOCK_HIT_CODE
    from .period import AccountingPeriod, default_period_for_year
except (ImportError, ModuleNotFoundError):
    from sqlite_writer import euros_to_cents
    from accounts.journal import JournalEntry, JournalLine
    from accounts.openings import STOCK_CODE, STOCK_HIT_CODE
    from accounts.period import AccountingPeriod, default_period_for_year

# P&L side of open↔close stock adjustment
STOCK_MOVEMENT_CODE = "5100"
STOCK_MOVEMENT_NAME = "Stock movement (open/close adjustment)"

# Deterministic source keys (not bank txns) — preserved when cash journals rebuild
YE_STOCK_SOURCE_PREFIX = "ye-stock:"


@dataclass(frozen=True)
class YeStockFigures:
    """Agreed open/close euros for YE stock journals."""

    farming_open: float
    farming_close: float
    hit_open: float
    hit_close: float


# Locked 2024 figures (Tim 2026-08-15)
YE_2024_STOCK = YeStockFigures(
    farming_open=138_727.00,
    farming_close=99_707.00,
    hit_open=25_000.00,
    hit_close=22_841.20,
)


def ye_stock_source_uuid(year: int, kind: str) -> str:
    return f"{YE_STOCK_SOURCE_PREFIX}{year}:{kind}"


def _movement_entry(
    *,
    year: int,
    kind: str,
    stock_code: str,
    open_euros: float,
    close_euros: float,
    period: AccountingPeriod,
) -> Optional[JournalEntry]:
    open_c = euros_to_cents(open_euros)
    close_c = euros_to_cents(close_euros)
    delta = close_c - open_c  # positive = stock increase
    if delta == 0:
        return None

    entry_date = f"31 Dec {year}"
    narration = (
        f"YE {year} stock movement ({kind}): "
        f"open {open_euros:,.2f} → close {close_euros:,.2f}"
    )
    source = ye_stock_source_uuid(year, kind)
    abs_cents = abs(delta)

    if delta < 0:
        # Decrease stock → charge P&L
        lines = [
            JournalLine(
                account_code=STOCK_MOVEMENT_CODE,
                debit_cents=abs_cents,
                memo=narration,
            ),
            JournalLine(
                account_code=stock_code,
                credit_cents=abs_cents,
                memo=narration,
            ),
        ]
    else:
        # Increase stock → credit P&L
        lines = [
            JournalLine(
                account_code=stock_code,
                debit_cents=abs_cents,
                memo=narration,
            ),
            JournalLine(
                account_code=STOCK_MOVEMENT_CODE,
                credit_cents=abs_cents,
                memo=narration,
            ),
        ]

    entry = JournalEntry(
        entry_date=entry_date,
        narration=narration,
        source_transaction_uuid=source,
        lines=lines,
        status="DRAFT",
        review_required=False,
        period_label=period.label,
        entry_uuid=str(
            uuid.uuid5(uuid.NAMESPACE_URL, f"bookkeeping:journal:{source}")
        ),
    )
    entry.assert_balanced()
    return entry


def build_ye_stock_entries(
    year: int,
    figures: YeStockFigures,
    *,
    period: Optional[AccountingPeriod] = None,
) -> List[JournalEntry]:
    """Build farming + HIT YE stock movement journals (omit zero movements)."""
    period = period or default_period_for_year(year)
    entries: List[JournalEntry] = []
    for kind, code, open_e, close_e in (
        ("farming", STOCK_CODE, figures.farming_open, figures.farming_close),
        ("hit", STOCK_HIT_CODE, figures.hit_open, figures.hit_close),
    ):
        entry = _movement_entry(
            year=year,
            kind=kind,
            stock_code=code,
            open_euros=open_e,
            close_euros=close_e,
            period=period,
        )
        if entry is not None:
            entries.append(entry)
    return entries


def stock_movement_summary(figures: YeStockFigures) -> Sequence[dict]:
    """Rows for Accounts ODS Stock tab."""
    rows = []
    for label, code, o, c in (
        ("Horse farming", STOCK_CODE, figures.farming_open, figures.farming_close),
        ("Horses in training", STOCK_HIT_CODE, figures.hit_open, figures.hit_close),
    ):
        rows.append(
            {
                "label": label,
                "account_code": code,
                "open": o,
                "close": c,
                "movement": round(c - o, 2),
            }
        )
    return rows

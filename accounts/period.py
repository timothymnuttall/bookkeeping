#!/usr/bin/env python3
"""Accounting period for Stage 1 accounts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class AccountingPeriod:
    start_date: date
    end_date: date
    tax_year: int
    trade_name: str = "Thoroughbred breeding and farming"
    accounting_basis: str = "accrual"
    status: str = "draft"

    def __post_init__(self) -> None:
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        if self.accounting_basis not in {"accrual", "cash"}:
            raise ValueError(f"unsupported accounting_basis: {self.accounting_basis}")
        if self.status not in {"draft", "open", "closed"}:
            raise ValueError(f"unsupported status: {self.status}")

    @property
    def label(self) -> str:
        return f"{self.start_date.isoformat()}_{self.end_date.isoformat()}"


def default_period_for_year(year: int) -> AccountingPeriod:
    """Locked default: calendar year, Form 11 tax year = same year, accrual, draft."""
    return AccountingPeriod(
        start_date=date(year, 1, 1),
        end_date=date(year, 12, 31),
        tax_year=year,
        trade_name="Thoroughbred breeding and farming",
        accounting_basis="accrual",
        status="draft",
    )

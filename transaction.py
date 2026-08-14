#!/usr/bin/env python3
"""
transaction.py
---------------
Accounting-oriented Transaction model (Phase II Sprint 1).

**FROZEN (2026-08-10)** — field set locked for SQLite 1:1 storage.
See docs/TRANSACTION_MODEL_FROZEN.md. Do not add fields casually.

One row represents a single bank financial event. Immutable import fields are
populated by the parser; bookkeeping/accounting classification fields are
filled by the classifier (and later review). Debit/credit live only in journals.

Compatibility: legacy constructor kwargs and attribute names
(description, type, value, normalizedDesc, mapped_to_column) still work so the
existing PDF → ODS path does not need to change in this PR.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


# Review workflow statuses (accounts module will post only LOCKED rows later).
REVIEW_STATUSES = frozenset(
    {"UNREVIEWED", "AUTO_CLASSIFIED", "REVIEWED", "LOCKED"}
)
DIRECTIONS = frozenset({"IN", "OUT"})
CAPITAL_OR_REVENUE = frozenset({"CAPITAL", "REVENUE", "UNKNOWN"})


def _direction_from_legacy_type(tpe: str) -> str:
    t = (tpe or "").strip().lower()
    if t in ("inflow", "in"):
        return "IN"
    return "OUT"


def _legacy_type_from_direction(direction: str) -> str:
    return "inflow" if direction == "IN" else "outflow"


@dataclass
class Transaction:
    """
    Single bank financial event for bookkeeping → accounting handoff.

    Canonical fields use amount + direction (IN/OUT). Legacy ``value`` /
    ``type`` / ``description`` / ``normalizedDesc`` remain available as
    properties for existing callers.
    """

    date: str
    amount: float = 0.0
    direction: str = "OUT"
    raw_description: str = ""
    normalised_description: str = ""
    meaningful_description: str = ""
    bookkeeping_category: str = ""
    counterparty: str = ""
    transaction_type: str = ""
    ledger_account: str = ""
    capital_or_revenue: str = "UNKNOWN"
    business_percentage: int = 100
    review_status: str = "UNREVIEWED"
    review_required: bool = False
    review_reason: str = ""
    notes: str = ""
    source_document: str = ""
    source_page: Optional[int] = None
    transaction_uuid: str = field(default_factory=lambda: str(uuid.uuid4()))
    confidence: Optional[int] = None
    balance: Optional[float] = None
    # ODS compatibility until bookkeeping report reads bookkeeping_category
    mapped_to_column: str = ""

    def __init__(
        self,
        date: str,
        *,
        amount: Optional[float] = None,
        direction: Optional[str] = None,
        raw_description: str = "",
        normalised_description: Optional[str] = None,
        meaningful_description: Optional[str] = None,
        bookkeeping_category: str = "",
        counterparty: str = "",
        transaction_type: str = "",
        ledger_account: str = "",
        capital_or_revenue: str = "UNKNOWN",
        business_percentage: int = 100,
        review_status: str = "UNREVIEWED",
        review_required: bool = False,
        review_reason: str = "",
        notes: str = "",
        source_document: str = "",
        source_page: Optional[int] = None,
        transaction_uuid: Optional[str] = None,
        confidence: Optional[int] = None,
        balance: Optional[float] = None,
        mapped_to_column: str = "",
        # Legacy kwargs (PDF → ODS callers)
        description: Optional[str] = None,
        type: Optional[str] = None,
        value: Optional[float] = None,
        normalizedDesc: Optional[str] = None,
    ) -> None:
        if amount is None and value is not None:
            amount = abs(float(value))
        if amount is None:
            amount = 0.0

        if direction is None and type is not None:
            direction = _direction_from_legacy_type(type)
        if direction is None:
            direction = "OUT"
        direction = direction.upper()
        if direction not in DIRECTIONS:
            raise ValueError(f"direction must be IN or OUT, got {direction!r}")

        if meaningful_description is None and description is not None:
            meaningful_description = description
        if meaningful_description is None:
            meaningful_description = ""

        if normalised_description is None and normalizedDesc is not None:
            normalised_description = normalizedDesc
        if normalised_description is None:
            normalised_description = ""

        if capital_or_revenue not in CAPITAL_OR_REVENUE:
            raise ValueError(
                f"capital_or_revenue must be one of {sorted(CAPITAL_OR_REVENUE)}, "
                f"got {capital_or_revenue!r}"
            )
        if review_status not in REVIEW_STATUSES:
            raise ValueError(
                f"review_status must be one of {sorted(REVIEW_STATUSES)}, "
                f"got {review_status!r}"
            )
        if not (0 <= int(business_percentage) <= 100):
            raise ValueError(
                f"business_percentage must be 0–100, got {business_percentage!r}"
            )
        if confidence is not None and not (0 <= int(confidence) <= 100):
            raise ValueError(f"confidence must be 0–100 or None, got {confidence!r}")

        self.date = date
        self.amount = float(amount)
        self.direction = direction
        self.raw_description = raw_description or ""
        self.normalised_description = normalised_description
        self.meaningful_description = meaningful_description
        self.bookkeeping_category = bookkeeping_category or ""
        self.counterparty = counterparty or ""
        self.transaction_type = transaction_type or ""
        self.ledger_account = ledger_account or ""
        self.capital_or_revenue = capital_or_revenue
        self.business_percentage = int(business_percentage)
        self.review_status = review_status
        self.review_required = bool(review_required)
        self.review_reason = review_reason or ""
        self.notes = notes or ""
        self.source_document = source_document or ""
        self.source_page = source_page
        self.transaction_uuid = transaction_uuid or str(uuid.uuid4())
        self.confidence = None if confidence is None else int(confidence)
        self.balance = balance
        self.mapped_to_column = mapped_to_column or ""

        self.__post_init__()

    def __post_init__(self) -> None:
        """Parse date into day / month / year / date_value."""
        self.day, self.month, self.year, self.date_value = self._parse_date(self.date)

    @staticmethod
    def _parse_date(date_str: str):
        """Convert '05 May 2024' → day, month name, year, datetime."""
        try:
            dt = datetime.strptime(date_str.strip(), "%d %b %Y")
            return dt.day, dt.strftime("%B"), dt.year, dt
        except Exception:
            return None, None, None, None

    # ------------------------------------------------------------------
    # Compatibility properties (legacy attribute names)
    # ------------------------------------------------------------------
    @property
    def value(self) -> float:
        return self.amount

    @value.setter
    def value(self, val: float) -> None:
        self.amount = abs(float(val))

    @property
    def type(self) -> str:
        return _legacy_type_from_direction(self.direction)

    @type.setter
    def type(self, tpe: str) -> None:
        self.direction = _direction_from_legacy_type(tpe)

    @property
    def description(self) -> str:
        return self.meaningful_description

    @description.setter
    def description(self, desc: str) -> None:
        self.meaningful_description = desc

    @property
    def normalizedDesc(self) -> str:
        return self.normalised_description

    @normalizedDesc.setter
    def normalizedDesc(self, val: str) -> None:
        self.normalised_description = val

    # ------------------------------------------------------------------
    # Accessors (existing call sites)
    # ------------------------------------------------------------------
    def get_date_value(self) -> Optional[datetime]:
        return self.date_value

    def get_day(self) -> Optional[int]:
        return self.day

    def get_month(self) -> Optional[str]:
        return self.month

    def get_year(self) -> Optional[int]:
        return self.year

    def get_type(self) -> Optional[str]:
        return self.type

    def get_raw_description(self) -> Optional[str]:
        return self.raw_description

    def set_raw_description(self, rawDesc: str) -> None:
        self.raw_description = rawDesc

    def get_description(self) -> str:
        return self.meaningful_description

    def set_description(self, desc: str) -> None:
        self.meaningful_description = desc

    def get_normalized_desc(self) -> str:
        return self.normalised_description

    def set_normalized_desc(self, val: str) -> None:
        self.normalised_description = val

    def get_mapped_column(self) -> str:
        return self.mapped_to_column

    def set_mapped_column(self, val: str) -> None:
        self.mapped_to_column = val

    def get_value(self) -> float:
        return self.amount

    def set_value(self, val: float) -> None:
        self.amount = abs(float(val))

    def get_balance(self) -> Optional[float]:
        return self.balance

    def set_balance(self, val: float) -> None:
        self.balance = val

    def set_type(self, tpe: str) -> None:
        self.direction = _direction_from_legacy_type(tpe)

    @property
    def date_str(self) -> str:
        """Formatted date for spreadsheet export."""
        return self.date_value.strftime("%d %b %Y") if self.date_value else self.date

    def __repr__(self) -> str:
        sign = "+" if self.direction == "IN" else "-"
        return (
            f"Transaction({self.date_str}, {self.meaningful_description!r}, "
            f"{sign}{self.amount:.2f}, mapped_to={self.mapped_to_column!r}, "
            f"status={self.review_status!r})"
        )

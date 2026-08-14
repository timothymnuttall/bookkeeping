#!/usr/bin/env python3
"""Journal entry / line models (debit/credit live here, not on Transaction)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class JournalLine:
    account_code: str
    debit_cents: int = 0
    credit_cents: int = 0
    memo: str = ""

    def __post_init__(self) -> None:
        self.debit_cents = int(self.debit_cents or 0)
        self.credit_cents = int(self.credit_cents or 0)
        if self.debit_cents < 0 or self.credit_cents < 0:
            raise ValueError("debit/credit cents must be >= 0")
        if self.debit_cents and self.credit_cents:
            raise ValueError("a line cannot have both debit and credit")
        if not self.debit_cents and not self.credit_cents:
            raise ValueError("a line must have debit or credit")


@dataclass
class JournalEntry:
    entry_date: str
    narration: str
    source_transaction_uuid: str
    lines: List[JournalLine] = field(default_factory=list)
    status: str = "DRAFT"  # DRAFT until cash rows are LOCKED
    review_required: bool = False
    period_label: str = ""
    entry_uuid: Optional[str] = None

    def total_debits(self) -> int:
        return sum(ln.debit_cents for ln in self.lines)

    def total_credits(self) -> int:
        return sum(ln.credit_cents for ln in self.lines)

    def is_balanced(self) -> bool:
        return self.total_debits() == self.total_credits() and self.total_debits() > 0

    def assert_balanced(self) -> None:
        if not self.is_balanced():
            raise ValueError(
                f"journal not balanced: DR {self.total_debits()} CR {self.total_credits()} "
                f"({self.source_transaction_uuid})"
            )

#!/usr/bin/env python3
"""Build JournalEntry objects from bank Transactions (in-memory)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Iterable, List, Optional

try:
    from ..transaction import Transaction
    from .journal import JournalEntry, JournalLine
    from .mapper import BookkeepingToLedgerMapper
    from .period import AccountingPeriod, default_period_for_year
except (ImportError, ModuleNotFoundError):
    from transaction import Transaction
    from accounts.journal import JournalEntry, JournalLine
    from accounts.mapper import BookkeepingToLedgerMapper
    from accounts.period import AccountingPeriod, default_period_for_year


@dataclass
class PostResult:
    entries: List[JournalEntry]
    posted: int
    skipped: int
    review_flagged: int


class JournalPoster:
    """
    Create draft cash journals from bank transactions.

    Prefer LOCKED rows; ``allow_draft=True`` also posts AUTO_CLASSIFIED / others
    and labels entries as DRAFT.
    """

    def __init__(
        self,
        mapper: Optional[BookkeepingToLedgerMapper] = None,
        period: Optional[AccountingPeriod] = None,
    ):
        self.mapper = mapper or BookkeepingToLedgerMapper()
        self.period = period

    def build_entry(self, txn: Transaction, *, draft: bool = True) -> JournalEntry:
        period = self.period or default_period_for_year(txn.get_year() or 2025)
        posting = self.mapper.map_transaction(txn)
        if posting.amount_cents <= 0:
            raise ValueError("cannot post zero-amount transaction")

        narration = (
            txn.meaningful_description
            or txn.raw_description
            or txn.transaction_type
            or "bank transaction"
        )
        lines = [
            JournalLine(
                account_code=posting.debit_code,
                debit_cents=posting.amount_cents,
                memo=narration,
            ),
            JournalLine(
                account_code=posting.credit_code,
                credit_cents=posting.amount_cents,
                memo=narration,
            ),
        ]
        entry = JournalEntry(
            entry_date=txn.date_str,
            narration=narration,
            source_transaction_uuid=txn.transaction_uuid,
            lines=lines,
            status="DRAFT" if draft else "POSTED",
            review_required=posting.review_required
            or bool(txn.review_required)
            or posting.debit_code == posting.credit_code,
            period_label=period.label,
            entry_uuid=str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"bookkeeping:journal:{txn.transaction_uuid}",
                )
            ),
        )
        if posting.reason and posting.review_required:
            entry.narration = f"{narration} [{posting.reason}]"
        entry.assert_balanced()
        return entry

    def build_entries(
        self,
        transactions: Iterable[Transaction],
        *,
        locked_only: bool = False,
        allow_draft: bool = True,
    ) -> PostResult:
        entries: List[JournalEntry] = []
        skipped = 0
        review_flagged = 0
        for txn in transactions:
            status = (txn.review_status or "").upper()
            if locked_only and status != "LOCKED":
                skipped += 1
                continue
            if not allow_draft and status != "LOCKED":
                skipped += 1
                continue
            if euros_zero(txn):
                skipped += 1
                continue
            draft = status != "LOCKED"
            try:
                entry = self.build_entry(txn, draft=draft)
            except ValueError:
                skipped += 1
                continue
            if entry.review_required:
                review_flagged += 1
            entries.append(entry)
        return PostResult(
            entries=entries,
            posted=len(entries),
            skipped=skipped,
            review_flagged=review_flagged,
        )


def euros_zero(txn: Transaction) -> bool:
    try:
        from ..sqlite_writer import euros_to_cents
    except (ImportError, ModuleNotFoundError):
        from sqlite_writer import euros_to_cents
    return euros_to_cents(txn.amount) <= 0

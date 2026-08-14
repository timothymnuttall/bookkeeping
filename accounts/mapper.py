#!/usr/bin/env python3
"""
Map a bank Transaction to a balanced cash journal posting suggestion.

Debit/credit are derived here; they are never stored on Transaction.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

try:
    from ..transaction import Transaction
    from ..sqlite_writer import euros_to_cents
except (ImportError, ModuleNotFoundError):
    from transaction import Transaction
    from sqlite_writer import euros_to_cents

BANK_CODE = "1000"
DRAWINGS_CODE = "3200"
LOANS_CODE = "2200"
SUSPENSE_CODE = "9999"
CAPITAL_DEFAULT = "1500"
INCOME_DEFAULT = "4200"
EXPENSE_DEFAULT = "6100"


@dataclass(frozen=True)
class LedgerPosting:
    """Suggested DR/CR account codes for one bank event."""

    debit_code: str
    credit_code: str
    amount_cents: int
    review_required: bool = False
    reason: str = ""


class BookkeepingToLedgerMapper:
    """
    Cash-only mapping from frozen Transaction fields.

    Uses ``ledger_account`` when present; otherwise falls back by transaction_type.
    Unmapped / transfer types go to suspense and flag review.
    """

    def map_transaction(self, txn: Transaction) -> LedgerPosting:
        amount_cents = euros_to_cents(txn.amount)
        if amount_cents <= 0:
            return LedgerPosting(
                SUSPENSE_CODE,
                SUSPENSE_CODE,
                0,
                review_required=True,
                reason="zero or negative amount",
            )

        ttype = (txn.transaction_type or "").strip().upper() or "UNKNOWN"
        ledger = (txn.ledger_account or "").strip()
        direction = (txn.direction or "OUT").strip().upper()

        debit, credit, review, reason = self._pair(direction, ttype, ledger)
        return LedgerPosting(
            debit_code=debit,
            credit_code=credit,
            amount_cents=amount_cents,
            review_required=review,
            reason=reason,
        )

    def _pair(
        self, direction: str, ttype: str, ledger: str
    ) -> Tuple[str, str, bool, str]:
        """Return (debit_code, credit_code, review_required, reason)."""
        # Transfers: bank vs suspense pending allocation
        if ttype in {"TRANSFER", "INTERNAL_TRANSFER"}:
            if direction == "OUT":
                return SUSPENSE_CODE, BANK_CODE, True, "transfer needs allocation"
            return BANK_CODE, SUSPENSE_CODE, True, "transfer needs allocation"

        if ttype == "UNKNOWN" and not ledger:
            if direction == "IN":
                return BANK_CODE, SUSPENSE_CODE, True, "unclassified inflow"
            return SUSPENSE_CODE, BANK_CODE, True, "unclassified outflow"

        if direction == "OUT":
            return self._out_pair(ttype, ledger)
        return self._in_pair(ttype, ledger)

    def _out_pair(self, ttype: str, ledger: str) -> Tuple[str, str, bool, str]:
        # DR nominal / BS, CR bank
        if ttype == "DRAWINGS":
            return ledger or DRAWINGS_CODE, BANK_CODE, False, ""
        if ttype == "LOAN_REPAYMENT":
            return ledger or LOANS_CODE, BANK_CODE, False, ""
        if ttype == "TAX_PAYMENT":
            return ledger or DRAWINGS_CODE, BANK_CODE, True, "tax coding review"
        if ttype == "CAPITAL_PURCHASE":
            return ledger or CAPITAL_DEFAULT, BANK_CODE, True, "link to FA register later"
        if ttype == "INVESTMENT_PURCHASE":
            return ledger or "1400", BANK_CODE, True, "investment coding review"
        if ttype in {"EXPENSE", "BANK_CHARGE", "INTEREST"}:
            return ledger or EXPENSE_DEFAULT, BANK_CODE, not bool(ledger), ""
        if ledger:
            return ledger, BANK_CODE, False, ""
        return SUSPENSE_CODE, BANK_CODE, True, f"unmapped OUT type {ttype}"

    def _in_pair(self, ttype: str, ledger: str) -> Tuple[str, str, bool, str]:
        # DR bank, CR nominal / BS
        if ttype in {"INCOME", "EMPLOYMENT_INCOME"}:
            return BANK_CODE, ledger or (
                "4300" if ttype == "EMPLOYMENT_INCOME" else INCOME_DEFAULT
            ), not bool(ledger), ""
        if ttype == "LOAN_RECEIVED":
            return BANK_CODE, ledger or LOANS_CODE, False, ""
        if ttype == "CAPITAL_INTRODUCED":
            return BANK_CODE, ledger or "3000", False, ""
        if ttype == "CAPITAL_SALE":
            return BANK_CODE, ledger or CAPITAL_DEFAULT, True, "link to FA register later"
        if ttype == "INVESTMENT_SALE":
            return BANK_CODE, ledger or "1400", True, "investment coding review"
        if ttype == "INTEREST":
            return BANK_CODE, ledger or INCOME_DEFAULT, not bool(ledger), ""
        if ledger:
            return BANK_CODE, ledger, False, ""
        return BANK_CODE, SUSPENSE_CODE, True, f"unmapped IN type {ttype}"

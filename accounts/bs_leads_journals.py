#!/usr/bin/env python3
"""Year-end BS leads: debtors, creditors/accruals, business loans."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

try:
    from ..sqlite_writer import euros_to_cents
    from .journal import JournalEntry, JournalLine
    from .openings import (
        ACCRUALS_CODE,
        CAPITAL_CODE,
        DEBTORS_CODE,
        LOAN_CU_CODE,
        LOAN_MORTGAGE_CODE,
        LOAN_TERM_CODE,
    )
    from .period import AccountingPeriod, default_period_for_year
except (ImportError, ModuleNotFoundError):
    from sqlite_writer import euros_to_cents
    from accounts.journal import JournalEntry, JournalLine
    from accounts.openings import (
        ACCRUALS_CODE,
        CAPITAL_CODE,
        DEBTORS_CODE,
        LOAN_CU_CODE,
        LOAN_MORTGAGE_CODE,
        LOAN_TERM_CODE,
    )
    from accounts.period import AccountingPeriod, default_period_for_year

YE_BS_SOURCE_PREFIX = "ye-bs:"

# Clear opening debtor not in YE schedule
DEBTOR_WRITEOFF_CODE = "6800"
DEBTOR_WRITEOFF_NAME = "Bad debts / debtor write-offs"

BS_LEDGER_EXTRAS = [
    (DEBTOR_WRITEOFF_CODE, DEBTOR_WRITEOFF_NAME, "EXPENSE", "DEBIT"),
]


@dataclass(frozen=True)
class Ye2024BsLeads:
    """Agreed YE 2024 closing BS leads (Tim)."""

    debtors_close: float = 17_700.00  # Ryan Neary Motors
    accruals_close: float = 0.0
    term_loan_close: float = 0.0  # 2210 agri — cleared on completion
    mortgage_close: float = 0.0  # 2220 old house — cleared; new home loan personal
    cu_loan_close: float = 0.0  # 2230 cleared


YE_2024_BS_LEADS = Ye2024BsLeads()


def ye_bs_source_uuid(year: int, kind: str) -> str:
    return f"{YE_BS_SOURCE_PREFIX}{year}:{kind}"


def _entry(
    *,
    year: int,
    kind: str,
    narration: str,
    lines: List[JournalLine],
    period: AccountingPeriod,
    review: bool = True,
) -> JournalEntry:
    source = ye_bs_source_uuid(year, kind)
    entry = JournalEntry(
        entry_date=f"31 Dec {year}",
        narration=narration,
        source_transaction_uuid=source,
        lines=lines,
        status="DRAFT",
        review_required=review,
        period_label=period.label,
        entry_uuid=str(
            uuid.uuid5(uuid.NAMESPACE_URL, f"bookkeeping:journal:{source}")
        ),
    )
    entry.assert_balanced()
    return entry


def build_ye_bs_lead_entries(
    year: int,
    *,
    debtors_open: float,
    accruals_open: float,
    term_loan_open: float,
    mortgage_open: float,
    cu_loan_open: float,
    figures: Ye2024BsLeads = YE_2024_BS_LEADS,
    period: Optional[AccountingPeriod] = None,
) -> List[JournalEntry]:
    """
    YE adjustments so BS leads match agreed closes.

    Debtors: cash already holds Neary net €17,700 on 1100; clear opening
    debtor (€356.48) so close = €17,700.

    Accruals / business loans: reverse openings to agreed closes (loans via
    capital — solicitor completion; full sale journals later).
    """
    period = period or default_period_for_year(year)
    entries: List[JournalEntry] = []

    # --- Debtors: cash already holds Neary net at close; write off opening ---
    open_c = euros_to_cents(debtors_open)
    if open_c > 0:
        entries.append(
            _entry(
                year=year,
                kind="debtors-clear-opening",
                narration=(
                    f"YE {year} clear opening debtors €{debtors_open:,.2f} "
                    f"(YE schedule = Neary €{figures.debtors_close:,.2f} only)"
                ),
                lines=[
                    JournalLine(
                        DEBTOR_WRITEOFF_CODE, debit_cents=open_c, memo="opening debtor"
                    ),
                    JournalLine(
                        DEBTORS_CODE, credit_cents=open_c, memo="opening debtor"
                    ),
                ],
                period=period,
            )
        )

    # --- Accruals 2010 → 0 ---
    acc_open_c = euros_to_cents(accruals_open)
    acc_close_c = euros_to_cents(figures.accruals_close)
    acc_delta = acc_close_c - acc_open_c  # negative = reduce liability
    if acc_delta < 0:
        cents = abs(acc_delta)
        entries.append(
            _entry(
                year=year,
                kind="accruals",
                narration=(
                    f"YE {year} clear accruals/creditors "
                    f"€{accruals_open:,.2f} → €{figures.accruals_close:,.2f}"
                ),
                lines=[
                    JournalLine(ACCRUALS_CODE, debit_cents=cents, memo="clear accruals"),
                    JournalLine(
                        "6100",
                        credit_cents=cents,
                        memo="release opening accrual (review)",
                    ),
                ],
                period=period,
            )
        )
    elif acc_delta > 0:
        cents = acc_delta
        entries.append(
            _entry(
                year=year,
                kind="accruals",
                narration=(
                    f"YE {year} accrue creditors "
                    f"€{accruals_open:,.2f} → €{figures.accruals_close:,.2f}"
                ),
                lines=[
                    JournalLine("6100", debit_cents=cents, memo="YE accrual"),
                    JournalLine(ACCRUALS_CODE, credit_cents=cents, memo="YE accrual"),
                ],
                period=period,
            )
        )

    # --- Business loans → 0 via capital (solicitor completion) ---
    for kind, code, open_e, close_e, label in (
        ("loan-term", LOAN_TERM_CODE, term_loan_open, figures.term_loan_close, "agri term loan"),
        (
            "loan-mortgage",
            LOAN_MORTGAGE_CODE,
            mortgage_open,
            figures.mortgage_close,
            "BOI mortgage (old)",
        ),
        ("loan-cu", LOAN_CU_CODE, cu_loan_open, figures.cu_loan_close, "Credit Union loan"),
    ):
        open_cents = euros_to_cents(open_e)
        close_cents = euros_to_cents(close_e)
        delta = close_cents - open_cents  # negative = reduce liability
        if delta == 0:
            continue
        cents = abs(delta)
        if delta < 0:
            # DR loan, CR capital
            entries.append(
                _entry(
                    year=year,
                    kind=kind,
                    narration=(
                        f"YE {year} clear {label} €{open_e:,.2f} → €{close_e:,.2f} "
                        f"(solicitor completion; sale/CGT journals later)"
                    ),
                    lines=[
                        JournalLine(code, debit_cents=cents, memo=label),
                        JournalLine(
                            CAPITAL_CODE, credit_cents=cents, memo="completion clearing"
                        ),
                    ],
                    period=period,
                )
            )
        else:
            entries.append(
                _entry(
                    year=year,
                    kind=kind,
                    narration=f"YE {year} increase {label} to €{close_e:,.2f}",
                    lines=[
                        JournalLine(
                            CAPITAL_CODE, debit_cents=cents, memo="completion clearing"
                        ),
                        JournalLine(code, credit_cents=cents, memo=label),
                    ],
                    period=period,
                )
            )

    return entries


def bs_leads_summary_rows(
    *,
    debtors_open: float,
    accruals_open: float,
    term_loan_open: float,
    mortgage_open: float,
    cu_loan_open: float,
    figures: Ye2024BsLeads = YE_2024_BS_LEADS,
) -> List[Dict[str, Any]]:
    """Rows for Accounts ODS BS_leads tab."""
    return [
        {
            "label": "Trade debtors",
            "account_code": DEBTORS_CODE,
            "open": debtors_open,
            "close": figures.debtors_close,
            "note": "YE = Ryan Neary Motors; opening cleared by write-off",
        },
        {
            "label": "Accruals / creditors",
            "account_code": ACCRUALS_CODE,
            "open": accruals_open,
            "close": figures.accruals_close,
            "note": "Nothing outstanding; stud fees contingent",
        },
        {
            "label": "BOI agri term loan (land)",
            "account_code": LOAN_TERM_CODE,
            "open": term_loan_open,
            "close": figures.term_loan_close,
            "note": "Cleared on solicitor completion",
        },
        {
            "label": "BOI mortgage (old house)",
            "account_code": LOAN_MORTGAGE_CODE,
            "open": mortgage_open,
            "close": figures.mortgage_close,
            "note": "Cleared; new home mortgage personal (excluded)",
        },
        {
            "label": "Credit Union loan",
            "account_code": LOAN_CU_CODE,
            "open": cu_loan_open,
            "close": figures.cu_loan_close,
            "note": "Cleared on completion",
        },
    ]

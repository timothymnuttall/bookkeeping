#!/usr/bin/env python3
"""
Share (Xilinx SPS / Pershing) disposal — 2024 CGT workings + draft journals.

Validated against:
  - 2024/collateral/MercerStatement.pdf (SPS allocations; bonus + salary forgone)
  - Bank: Pershing IN 29 Feb 2024 €122,271.74

Supersedes incorrect totals in 2024/output/xilinx.csv (Aug-2004 bonus typo;
purchase €16,811.03 double-counted bonus).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import List, Optional

try:
    from ..sqlite_writer import euros_to_cents
    from .journal import JournalEntry, JournalLine
    from .openings import CAPITAL_CODE, INVESTMENTS_CODE
    from .period import AccountingPeriod, default_period_for_year
except (ImportError, ModuleNotFoundError):
    from sqlite_writer import euros_to_cents
    from accounts.journal import JournalEntry, JournalLine
    from accounts.openings import CAPITAL_CODE, INVESTMENTS_CODE
    from accounts.period import AccountingPeriod, default_period_for_year

try:
    from .financial_statements import DRAWINGS_CODE
except (ImportError, ModuleNotFoundError):
    from accounts.financial_statements import DRAWINGS_CODE

YE_CGT_SOURCE_PREFIX = "ye-cgt:"
CGT_PAYABLE_CODE = "2300"
CGT_PAYABLE_NAME = "Tax / CGT payable"


@dataclass(frozen=True)
class ShareCgt2024:
    """Locked draft figures for Xilinx SPS → Pershing disposal."""

    # MercerStatement.pdf footer
    mercer_bonus_euros: float = 6_088.47
    mercer_salary_forgone_euros: float = 5_634.09
    # Bank Pershing 29 Feb 2024
    proceeds_euros: float = 122_271.74
    # Irish CGT rate (standard rate used in prior workings)
    cgt_rate: float = 0.33
    # s.1084 late filing surcharge — 10% band (return after 31 Dec following YE)
    late_filing_surcharge_rate: float = 0.10

    @property
    def base_cost_euros(self) -> float:
        """SPS base = bonus + salary forgone (Mercer). Never on opening TB as an asset."""
        return round(self.mercer_bonus_euros + self.mercer_salary_forgone_euros, 2)

    @property
    def chargeable_gain_euros(self) -> float:
        return round(self.proceeds_euros - self.base_cost_euros, 2)

    @property
    def cgt_euros(self) -> float:
        return round(self.chargeable_gain_euros * self.cgt_rate, 2)

    @property
    def late_filing_surcharge_euros(self) -> float:
        """10% of CGT (cap €63,485 — not binding here). Daily late-payment interest excluded."""
        return round(self.cgt_euros * self.late_filing_surcharge_rate, 2)

    @property
    def total_payable_euros(self) -> float:
        return round(self.cgt_euros + self.late_filing_surcharge_euros, 2)


SHARE_CGT_2024 = ShareCgt2024()


def ye_cgt_source_uuid(year: int, kind: str) -> str:
    return f"{YE_CGT_SOURCE_PREFIX}{year}:{kind}"


def workings_rows(fig: ShareCgt2024 = SHARE_CGT_2024) -> List[dict]:
    """Rows for a simple CSV / ODS note."""
    return [
        {"item": "Source — Mercer bonus (Euro)", "amount": fig.mercer_bonus_euros},
        {
            "item": "Source — Mercer salary forgone (Euro)",
            "amount": fig.mercer_salary_forgone_euros,
        },
        {"item": "Base cost (bonus + salary forgone)", "amount": fig.base_cost_euros},
        {
            "item": "Proceeds — Pershing bank 29 Feb 2024",
            "amount": fig.proceeds_euros,
        },
        {"item": "Chargeable gain", "amount": fig.chargeable_gain_euros},
        {"item": f"CGT @ {fig.cgt_rate:.0%}", "amount": fig.cgt_euros},
        {
            "item": f"Late filing surcharge @ {fig.late_filing_surcharge_rate:.0%} (s.1084)",
            "amount": fig.late_filing_surcharge_euros,
        },
        {"item": "Total CGT + surcharge payable", "amount": fig.total_payable_euros},
        {
            "item": "Note — base cost not on YE 2023 TB as an asset "
            "(salary forgone already suffered historically); "
            "accounts book proceeds to capital + CGT/surcharge liability only",
            "amount": "",
        },
        {
            "item": "Note — daily late-payment interest excluded (Tim); "
            "supersedes xilinx.csv purchase 16811.03 / CGT 34749.32",
            "amount": "",
        },
        {
            "item": "2025 payments (actual): 19000 + 14479.32 = 33479.32; "
            f"shortfall vs CGT+surcharge ≈ {round(fig.total_payable_euros - 33479.32, 2)}",
            "amount": "",
        },
    ]


def _entry(
    *,
    year: int,
    kind: str,
    narration: str,
    lines: List[JournalLine],
    period: AccountingPeriod,
) -> JournalEntry:
    source = ye_cgt_source_uuid(year, kind)
    entry = JournalEntry(
        entry_date=f"29 Feb {year}" if kind.startswith("shares") else f"31 Dec {year}",
        narration=narration,
        source_transaction_uuid=source,
        lines=lines,
        status="DRAFT",
        review_required=True,
        period_label=period.label,
        entry_uuid=str(
            uuid.uuid5(uuid.NAMESPACE_URL, f"bookkeeping:journal:{source}")
        ),
    )
    entry.assert_balanced()
    return entry


def build_share_cgt_entries(
    year: int = 2024,
    fig: ShareCgt2024 = SHARE_CGT_2024,
    period: Optional[AccountingPeriod] = None,
) -> List[JournalEntry]:
    """
    Draft journals:

    1. Reclass Pershing proceeds off 1400 (prize bonds) onto capital —
       cash journal had wrongly CR 1400.
    2. Raise CGT payable; charge drawings (personal tax).
    3. Late filing surcharge (10% band); charge drawings.
    """
    if year != 2024:
        raise ValueError("share CGT journals currently locked to 2024 figures")
    period = period or default_period_for_year(year)
    proceeds = euros_to_cents(fig.proceeds_euros)
    cgt = euros_to_cents(fig.cgt_euros)
    surcharge = euros_to_cents(fig.late_filing_surcharge_euros)

    entries = [
        _entry(
            year=year,
            kind="shares-reclass",
            narration=(
                f"Reclass Pershing share sale proceeds off investments {INVESTMENTS_CODE} "
                f"to capital (Mercer SPS base cost €{fig.base_cost_euros:,.2f} for CGT only; "
                f"gain €{fig.chargeable_gain_euros:,.2f})"
            ),
            lines=[
                JournalLine(INVESTMENTS_CODE, debit_cents=proceeds),
                JournalLine(CAPITAL_CODE, credit_cents=proceeds),
            ],
            period=period,
        ),
        _entry(
            year=year,
            kind="shares-cgt",
            narration=(
                f"CGT on Xilinx SPS / Pershing disposal @ {fig.cgt_rate:.0%} "
                f"on gain €{fig.chargeable_gain_euros:,.2f} (DRAFT)"
            ),
            lines=[
                JournalLine(DRAWINGS_CODE, debit_cents=cgt),
                JournalLine(CGT_PAYABLE_CODE, credit_cents=cgt),
            ],
            period=period,
        ),
        _entry(
            year=year,
            kind="shares-surcharge",
            narration=(
                f"Late filing surcharge @ {fig.late_filing_surcharge_rate:.0%} "
                f"on CGT €{fig.cgt_euros:,.2f} (s.1084 10% band; DRAFT; "
                f"daily late-payment interest excluded)"
            ),
            lines=[
                JournalLine(DRAWINGS_CODE, debit_cents=surcharge),
                JournalLine(CGT_PAYABLE_CODE, credit_cents=surcharge),
            ],
            period=period,
        ),
    ]
    return entries

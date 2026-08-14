#!/usr/bin/env python3
"""
review_report.py
----------------
Sprint 1 helper: summarise classification quality and export a fillable review CSV.

Workflow:
  1. Run main.py --review-report
  2. Edit review_items_<year>.csv — set apply=yes and correct the rule fields
  3. Run apply_review_to_rules.py to update that year's Sprint 1 CSVs
  4. Re-run main.py — those items should classify cleanly

Does not change ODS generation.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import List, Sequence

try:
    from .transaction import Transaction
except (ImportError, ModuleNotFoundError):
    from transaction import Transaction


# Columns the human edits / confirms before apply_review_to_rules.py
REVIEW_EDIT_FIELDS = [
    "apply",  # set to yes to promote this row into Sprint 1 rules
    "pattern",  # substring matched against normalised bank text
    "meaningful_description",
    "counterparty",
    "counterparty_type",  # SUPPLIER / CUSTOMER / AGENT / BANK / REVENUE / OWNER / EMPLOYER / OTHER
    "bookkeeping_category",  # ODS column name, e.g. creditors / motor / drawings
    "transaction_type",
    "ledger_account",
    "business_percentage",
    "rule_review_required",  # usually false once you've fixed the row
]

# Context only (helpful while editing; not required to apply)
REVIEW_CONTEXT_FIELDS = [
    "date",
    "direction",
    "amount",
    "raw_description",
    "normalised_description",
    "mapped_to_column",
    "review_status",
    "review_required",
    "confidence",
    "review_reason",
    "source_page",
    "transaction_uuid",
]

REVIEW_CSV_FIELDS = REVIEW_EDIT_FIELDS + REVIEW_CONTEXT_FIELDS


def transactions_needing_review(transactions: Sequence[Transaction]) -> List[Transaction]:
    """UNREVIEWED, explicit review_required, or confidence below 100 when set."""
    out: List[Transaction] = []
    for t in transactions:
        if getattr(t, "review_required", False):
            out.append(t)
            continue
        status = getattr(t, "review_status", "") or ""
        if status in {"UNREVIEWED"}:
            out.append(t)
            continue
        conf = getattr(t, "confidence", None)
        if conf is not None and conf < 100:
            out.append(t)
    return out


def print_classification_summary(transactions: Sequence[Transaction], year: int) -> None:
    statuses = Counter(
        getattr(t, "review_status", "UNREVIEWED") or "UNREVIEWED" for t in transactions
    )
    needing = transactions_needing_review(transactions)
    with_ledger = sum(1 for t in transactions if getattr(t, "ledger_account", ""))
    with_counterparty = sum(1 for t in transactions if getattr(t, "counterparty", ""))

    print("\n—— Classification summary ——")
    print(f"Year {year}: {len(transactions)} transactions")
    for status, count in sorted(statuses.items()):
        print(f"  {status}: {count}")
    print(f"  needing review: {len(needing)}")
    print(f"  with ledger_account: {with_ledger}")
    print(f"  with counterparty: {with_counterparty}")


def _suggest_pattern(txn: Transaction) -> str:
    """Prefer normalised text; fall back to raw lowercased."""
    norm = (getattr(txn, "normalised_description", "") or "").strip()
    if norm:
        return norm
    return (txn.raw_description or "").strip().lower()


def _suggest_counterparty_type(counterparty: str, transaction_type: str, meaning: str = "") -> str:
    name = (counterparty or "").lower()
    ttype = (transaction_type or "").upper()
    meaning_l = (meaning or "").lower()
    if not counterparty and "salary" not in meaning_l and "employ" not in meaning_l:
        return ""
    if "salary" in meaning_l or "employ" in meaning_l or "employer" in name:
        return "EMPLOYER"
    if not counterparty:
        return ""
    if "goff" in name or "auction" in name or "agent" in meaning_l:
        return "AGENT"
    if "revenue" in name or "tax" in name:
        return "REVENUE"
    if ttype in {"LOAN_REPAYMENT", "LOAN_RECEIVED", "INTEREST", "BANK_CHARGE"} or "bank" in name:
        return "BANK"
    if ttype in {"DRAWINGS", "CAPITAL_INTRODUCED"}:
        return "OWNER"
    return "SUPPLIER"


def write_review_csv(
    transactions: Sequence[Transaction],
    out_path: Path,
) -> Path:
    """
    Write a fillable review CSV.

    Edit the leading columns, set apply=yes on rows to promote, then run
    apply_review_to_rules.py against this file and the year collateral folder.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = transactions_needing_review(transactions)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REVIEW_CSV_FIELDS)
        w.writeheader()
        for t in rows:
            category = t.bookkeeping_category or t.mapped_to_column
            w.writerow(
                {
                    "apply": "",
                    "pattern": _suggest_pattern(t),
                    "meaningful_description": t.meaningful_description,
                    "counterparty": t.counterparty,
                    "counterparty_type": _suggest_counterparty_type(
                        t.counterparty, t.transaction_type, t.meaningful_description
                    ),
                    "bookkeeping_category": category,
                    "transaction_type": t.transaction_type,
                    "ledger_account": t.ledger_account,
                    "business_percentage": t.business_percentage,
                    "rule_review_required": "true" if t.review_required else "false",
                    "date": t.date,
                    "direction": t.direction,
                    "amount": f"{t.amount:.2f}",
                    "raw_description": t.raw_description,
                    "normalised_description": t.normalised_description,
                    "mapped_to_column": t.mapped_to_column,
                    "review_status": t.review_status,
                    "review_required": t.review_required,
                    "confidence": "" if t.confidence is None else t.confidence,
                    "review_reason": t.review_reason,
                    "source_page": "" if t.source_page is None else t.source_page,
                    "transaction_uuid": t.transaction_uuid,
                }
            )
    return out_path

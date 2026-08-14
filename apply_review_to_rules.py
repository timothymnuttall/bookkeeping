#!/usr/bin/env python3
"""
apply_review_to_rules.py
------------------------
Read a filled review_items_YYYY.csv and upsert Sprint 1 rule CSVs in a
year's collateral folder.

Only rows with apply=yes (or true/y/1) are applied.

Usage:
  python3 apply_review_to_rules.py \\
    --review ../2025/output/review_items_2025.csv \\
    --collateral ../2025/collateral

Then re-run:
  python3 main.py --config ../2025/collateral/bookkeepingColumns.yaml --year 2025 --review-report
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict, List


def _as_bool(val: str | bool | None) -> bool:
    return str(val or "").strip().lower() in {"1", "true", "yes", "y"}


def _safe_int(val, default: int = 100) -> int:
    try:
        return int(str(val).strip())
    except (TypeError, ValueError):
        return default


def _read_csv(path: Path) -> List[dict]:
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _write_csv(path: Path, fieldnames: List[str], rows: List[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def _upsert_by_key(
    rows: List[dict],
    key_field: str,
    key_value: str,
    new_row: dict,
) -> str:
    key_l = key_value.strip().lower()
    for i, row in enumerate(rows):
        if (row.get(key_field) or "").strip().lower() == key_l:
            rows[i] = {**row, **new_row}
            return "updated"
    rows.append(new_row)
    return "inserted"


def apply_review(review_path: Path, collateral: Path, dry_run: bool = False) -> dict:
    review_path = Path(review_path)
    collateral = Path(collateral)
    if not review_path.exists():
        raise FileNotFoundError(review_path)

    desc_path = collateral / "description_rules.csv"
    class_path = collateral / "classification_rules.csv"
    cp_path = collateral / "counterparties.csv"

    desc_fields = [
        "pattern",
        "meaning",
        "counterparty",
        "match_type",
        "priority",
        "review_required",
    ]
    class_fields = [
        "meaning",
        "bookkeeping_category",
        "transaction_type",
        "ledger_account",
        "business_percentage",
        "review_required",
    ]
    cp_fields = ["name", "type", "phone", "email", "notes"]

    desc_rows = _read_csv(desc_path)
    class_rows = _read_csv(class_path)
    cp_rows = _read_csv(cp_path)

    stats = {
        "applied": 0,
        "skipped": 0,
        "description_inserted": 0,
        "description_updated": 0,
        "classification_inserted": 0,
        "classification_updated": 0,
        "counterparties_inserted": 0,
        "counterparties_updated": 0,
        "errors": [],
    }

    with open(review_path, "r", encoding="utf-8-sig", newline="") as f:
        review_rows = list(csv.DictReader(f))

    for i, row in enumerate(review_rows, start=2):
        if not _as_bool(row.get("apply")):
            stats["skipped"] += 1
            continue

        pattern = (row.get("pattern") or "").strip()
        meaning = (row.get("meaningful_description") or "").strip()
        if not pattern or not meaning:
            stats["errors"].append(
                f"line {i}: apply=yes but missing pattern and/or meaningful_description"
            )
            continue

        counterparty = (row.get("counterparty") or "").strip()
        category = (
            row.get("bookkeeping_category") or row.get("mapped_to_column") or ""
        ).strip()
        if not category:
            stats["errors"].append(
                f"line {i}: apply=yes but missing bookkeeping_category"
            )
            continue

        ttype = (row.get("transaction_type") or "").strip()
        ledger = (row.get("ledger_account") or "").strip()
        biz = _safe_int(row.get("business_percentage"), 100)
        rule_review = "true" if _as_bool(row.get("rule_review_required")) else "false"
        cp_type = (row.get("counterparty_type") or "SUPPLIER").strip() or "SUPPLIER"

        desc_action = _upsert_by_key(
            desc_rows,
            "pattern",
            pattern,
            {
                "pattern": pattern,
                "meaning": meaning,
                "counterparty": counterparty,
                "match_type": "CONTAINS",
                "priority": "100",
                "review_required": rule_review,
            },
        )
        stats[f"description_{desc_action}"] += 1

        class_action = _upsert_by_key(
            class_rows,
            "meaning",
            meaning,
            {
                "meaning": meaning,
                "bookkeeping_category": category,
                "transaction_type": ttype,
                "ledger_account": ledger,
                "business_percentage": str(biz),
                "review_required": rule_review,
            },
        )
        stats[f"classification_{class_action}"] += 1

        if counterparty:
            cp_action = _upsert_by_key(
                cp_rows,
                "name",
                counterparty,
                {
                    "name": counterparty,
                    "type": cp_type,
                    "phone": "",
                    "email": "",
                    "notes": "",
                },
            )
            stats[f"counterparties_{cp_action}"] += 1

        stats["applied"] += 1

    if dry_run:
        print("Dry run — no files written.")
    else:
        _write_csv(desc_path, desc_fields, desc_rows)
        _write_csv(class_path, class_fields, class_rows)
        _write_csv(cp_path, cp_fields, cp_rows)

    return stats


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Apply filled review_items CSV into Sprint 1 rule CSVs"
    )
    ap.add_argument("--review", type=Path, required=True, help="Filled review_items_YYYY.csv")
    ap.add_argument(
        "--collateral",
        type=Path,
        required=True,
        help="Year collateral folder containing Sprint 1 CSVs",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and report actions without writing files",
    )
    args = ap.parse_args()

    stats = apply_review(args.review, args.collateral, dry_run=args.dry_run)
    print(f"✅ Applied {stats['applied']} review row(s); skipped {stats['skipped']}")
    print(
        f"   description_rules: +{stats['description_inserted']} / ~{stats['description_updated']}"
    )
    print(
        f"   classification_rules: +{stats['classification_inserted']} / ~{stats['classification_updated']}"
    )
    print(
        f"   counterparties: +{stats['counterparties_inserted']} / ~{stats['counterparties_updated']}"
    )
    for err in stats["errors"]:
        print(f"⚠️  {err}")
    if not args.dry_run:
        print(f"Updated rules in {args.collateral}")
        print("Re-run main.py --review-report to confirm the queue shrinks.")


if __name__ == "__main__":
    main()

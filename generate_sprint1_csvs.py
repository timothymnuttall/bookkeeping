#!/usr/bin/env python3
"""
generate_sprint1_csvs.py
------------------------
Build Sprint 1 mapping trio from a year's legacy collateral CSVs:

  map_raw_to_meaning.csv  → description_rules.csv
  map_meaning_to_column.csv → classification_rules.csv
  (+ counterparties.csv seeded from any counterparty column / heuristics)

Usage:
  python3 generate_sprint1_csvs.py /path/to/YYYY/collateral
  python3 generate_sprint1_csvs.py --all-years /path/to/accounts
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

# Optional known pattern → counterparty (extend over time; leave blank if unsure)
COUNTERPARTY_BY_PATTERN = {
    "pos<> brophy agris": "Brophy Agri",
    "pos<> kearneys": "Kearneys",
    "pos<> george kehoe": "George Kehoe",
    "365 online tadhg br": "Tadhg Browne",
    "365 online b and b": "B and B Veterinary",
    "365 online jeremy": "Jeremy (Farrier)",
    "365 online moira mc": "Moira Mc (Vet)",
    "365 online michael": "Michael (Vet)",
    "365 online boland a": "Boland (Solicitor)",
    "365 online dillon so": "Dillon (Solicitor)",
    "365 online goffs blo": "Goffs",
    "pos<> squarespace": "Squarespace",
    "pos<> sp equistore": "SP Equistore",
    "pos<> otoole skip": "O'Toole Skip",
    "posc<> ctb recycli": "CTB Recycling",
    "posc<> tw motors": "TW Motors",
    "posc<> ncbi portar": "NCBI Portarlington",
    "pos<> eflow.ie": "eFlow",
    "posc<> irish rail": "Irish Rail",
    "dd biis a/c sepa dd": "Bank of Ireland Insurance",
    "op/boi life sepa dd": "Bank of Ireland Life",
}

# meaning → (transaction_type, ledger_account, business_%, review_required)
TYPE_LEDGER = {
    "insurance": ("EXPENSE", "", "100", "true"),
    "agri loan": ("LOAN_REPAYMENT", "2200", "100", "true"),
    "jeep repairs": ("EXPENSE", "6200", "100", "false"),
    "personal": ("DRAWINGS", "3200", "0", "true"),
    "horse equipment": ("EXPENSE", "", "100", "true"),
    "horse books": ("EXPENSE", "", "100", "true"),
    "horse feed": ("EXPENSE", "5010", "100", "false"),
    "salary": ("EMPLOYMENT_INCOME", "4300", "100", "true"),
    "train travel": ("EXPENSE", "6200", "0", "true"),
    "train trave": ("EXPENSE", "6200", "0", "true"),
    "bank fee": ("BANK_CHARGE", "6600", "100", "false"),
    "bank fees": ("BANK_CHARGE", "6600", "100", "false"),
    "jeep test": ("EXPENSE", "6200", "100", "false"),
    "accountant": ("EXPENSE", "6100", "100", "false"),
    "vet": ("EXPENSE", "5020", "100", "false"),
    "horse website": ("EXPENSE", "", "100", "true"),
    "training fees": ("EXPENSE", "", "100", "true"),
    "tbd": ("UNKNOWN", "", "100", "true"),
    "travel": ("EXPENSE", "6200", "0", "true"),
    "farrier": ("EXPENSE", "5030", "100", "false"),
    "shed clearance": ("EXPENSE", "", "100", "true"),
    "solicitor": ("EXPENSE", "6100", "100", "false"),
    "goffs fees": ("EXPENSE", "", "100", "true"),
    "cash": ("DRAWINGS", "3200", "0", "true"),
    "office materials": ("EXPENSE", "", "100", "true"),
    "road toll": ("EXPENSE", "6200", "100", "false"),
    "diesel": ("EXPENSE", "6200", "100", "true"),
    "road tax": ("EXPENSE", "6200", "100", "false"),
    "internet": ("EXPENSE", "6400", "100", "true"),
    "hardware": ("EXPENSE", "", "100", "true"),
}

VAGUE_MEANINGS = {"tbd", "personal", "cheque", "unknown", ""}
MATCH_TYPE_TOKENS = {
    "substring",
    "subsring",
    "sbstring",
    "exact",
    "regex",
    "contains",
    "normalised",
    "normalized",
}


def _safe_int(val, default: int = 100) -> int:
    try:
        return int(str(val).strip())
    except (TypeError, ValueError):
        return default


def _normalize_legacy_raw_row(row: dict) -> dict | None:
    """
    Repair common malformed legacy rows (missing columns / typos like 'subsring').
    Returns None if the row should be skipped.
    """
    pattern = (row.get("keyword") or row.get("pattern") or "").strip()
    meaning = (row.get("meaning") or "").strip()
    type_ = (row.get("type") or "").strip()
    priority_raw = row.get("priority")
    case_raw = row.get("case_sensitive")

    if not pattern:
        return None

    # Missing meaning: meaning column holds match-type typo
    if meaning.lower() in MATCH_TYPE_TOKENS:
        print(f"⚠️  Skipping malformed raw map row (missing meaning): {pattern!r}")
        return None

    # Missing type column: type holds priority, priority holds case_sensitive
    if type_.isdigit() and str(priority_raw).strip().lower() in {"true", "false", ""}:
        priority_raw = type_
        type_ = "substring"

    # type accidentally holds another token / meaning fragment; priority not numeric
    priority = _safe_int(priority_raw, 100)
    if str(priority_raw).strip().lower() in MATCH_TYPE_TOKENS:
        # e.g. atmd,cash,h01550expense,subsring,100,false → priority became 'subsring'
        priority = 100

    return {
        "pattern": pattern,
        "meaning": meaning,
        "priority": str(priority),
        "counterparty": (row.get("counterparty") or "").strip(),
    }


def _guess_counterparty_from_pattern(pattern: str) -> str:
    key = pattern.strip().lower()
    if key in COUNTERPARTY_BY_PATTERN:
        return COUNTERPARTY_BY_PATTERN[key]
    # Weak heuristic: "365 online <name fragment>" → leave blank (needs review)
    return ""


def generate_for_collateral(collateral: Path) -> dict:
    raw_path = collateral / "map_raw_to_meaning.csv"
    meaning_path = collateral / "map_meaning_to_column.csv"
    if not raw_path.exists() or not meaning_path.exists():
        raise FileNotFoundError(
            f"Expected {raw_path.name} and {meaning_path.name} in {collateral}"
        )

    with open(raw_path, encoding="utf-8-sig") as f:
        raw_rows = list(csv.DictReader(f))

    desc_out = []
    seen_patterns = set()
    counterparties: dict[str, str] = {"Revenue Commissioners": "REVENUE"}

    for row in raw_rows:
        fixed = _normalize_legacy_raw_row(row)
        if not fixed:
            continue
        pattern = fixed["pattern"]
        meaning = fixed["meaning"]
        priority = fixed["priority"]
        key = pattern.lower()
        if key in seen_patterns:
            continue
        seen_patterns.add(key)

        cp = fixed["counterparty"] or _guess_counterparty_from_pattern(pattern)
        review = "true" if meaning.lower() in VAGUE_MEANINGS else "false"
        if cp:
            counterparties[cp] = "SUPPLIER"
        desc_out.append(
            {
                "pattern": pattern,
                "meaning": meaning,
                "counterparty": cp,
                "match_type": "CONTAINS",
                "priority": priority,
                "review_required": review,
            }
        )

    with open(meaning_path, encoding="utf-8-sig") as f:
        class_rows = list(csv.DictReader(f))

    class_out = []
    seen_meanings = set()
    for row in class_rows:
        meaning = (row.get("meaning") or "").strip()
        column = (row.get("column") or row.get("bookkeeping_category") or "").strip()
        if not meaning:
            continue
        key = meaning.lower()
        if key in seen_meanings:
            continue
        seen_meanings.add(key)
        ttype, ledger, biz, review = TYPE_LEDGER.get(
            key, ("EXPENSE", "", "100", "true")
        )
        class_out.append(
            {
                "meaning": meaning,
                "bookkeeping_category": column,
                "transaction_type": ttype,
                "ledger_account": ledger,
                "business_percentage": biz,
                "review_required": review,
            }
        )

    # If raw map produced "train travel" but classification only has typo key
    if "train travel" not in seen_meanings and "train trave" in seen_meanings:
        class_out.append(
            {
                "meaning": "train travel",
                "bookkeeping_category": "drawings",
                "transaction_type": "EXPENSE",
                "ledger_account": "6200",
                "business_percentage": "0",
                "review_required": "true",
            }
        )

    cp_rows = [
        {"name": n, "type": t, "phone": "", "email": "", "notes": ""}
        for n, t in sorted(counterparties.items())
    ]

    desc_path = collateral / "description_rules.csv"
    class_path = collateral / "classification_rules.csv"
    cp_path = collateral / "counterparties.csv"

    with open(desc_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "pattern",
                "meaning",
                "counterparty",
                "match_type",
                "priority",
                "review_required",
            ],
        )
        w.writeheader()
        w.writerows(desc_out)

    with open(class_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "meaning",
                "bookkeeping_category",
                "transaction_type",
                "ledger_account",
                "business_percentage",
                "review_required",
            ],
        )
        w.writeheader()
        w.writerows(class_out)

    with open(cp_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=["name", "type", "phone", "email", "notes"]
        )
        w.writeheader()
        w.writerows(cp_rows)

    return {
        "collateral": str(collateral),
        "description_rules": len(desc_out),
        "classification_rules": len(class_out),
        "counterparties": len(cp_rows),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate Sprint 1 CSVs per year collateral")
    ap.add_argument(
        "collateral",
        nargs="?",
        type=Path,
        help="Path to a single year collateral directory",
    )
    ap.add_argument(
        "--all-years",
        type=Path,
        help="Accounts root containing YYYY/collateral folders",
    )
    args = ap.parse_args()

    targets: list[Path] = []
    if args.all_years:
        root = args.all_years
        for child in sorted(root.iterdir()):
            if re.fullmatch(r"20\d{2}", child.name) and (child / "collateral").is_dir():
                targets.append(child / "collateral")
    elif args.collateral:
        targets.append(args.collateral)
    else:
        ap.error("Provide a collateral path or --all-years ROOT")

    for path in targets:
        stats = generate_for_collateral(path)
        print(
            f"✅ {stats['collateral']}: "
            f"{stats['description_rules']} description, "
            f"{stats['classification_rules']} classification, "
            f"{stats['counterparties']} counterparties"
        )


if __name__ == "__main__":
    main()

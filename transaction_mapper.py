#!/usr/bin/env python3
"""
transaction_mapper.py
---------------------
Maps raw bank descriptions into meaning + ODS column (and richer accounting
hints when the Sprint 1 CSV trio is present).

Preferred files (auto-discovered next to the configured legacy paths):
  description_rules.csv
  classification_rules.csv
  counterparties.csv

Legacy fallback (unchanged YAML config):
  map_raw_to_meaning.csv
  map_meaning_to_column.csv

``map_description(raw) -> (meaning, column)`` is preserved so the existing
PDF → ODS path keeps working (continuity principle).
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class DescriptionRule:
    pattern: str
    meaning: str
    counterparty: str = ""
    match_type: str = "CONTAINS"
    priority: int = 100
    review_required: bool = False


@dataclass(frozen=True)
class ClassificationRule:
    meaning: str
    bookkeeping_category: str
    transaction_type: str = ""
    ledger_account: str = ""
    business_percentage: int = 100
    review_required: bool = False


@dataclass
class ClassificationResult:
    """Richer result for Sprint 1+; ODS still uses meaning + bookkeeping_category."""

    normalised_description: str
    meaningful_description: str
    counterparty: str
    bookkeeping_category: str
    transaction_type: str
    ledger_account: str
    business_percentage: int
    review_required: bool
    review_reason: str
    matched_pattern: str = ""


def _as_bool(val: str | bool | None) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes", "y"}


def _safe_int(val, default: int = 100) -> int:
    try:
        return int(str(val).strip())
    except (TypeError, ValueError):
        return default


class TransactionMapper:
    def __init__(
        self,
        raw_to_meaning: Path | None,
        meaning_to_column: Path | None,
        debug: bool = False,
        description_rules: Path | None = None,
        classification_rules: Path | None = None,
        counterparties: Path | None = None,
    ):
        self.raw_to_meaning_path = Path(raw_to_meaning) if raw_to_meaning else None
        self.meaning_to_column_path = Path(meaning_to_column) if meaning_to_column else None
        self.debug = debug

        base = self._discovery_base()
        self.description_rules_path = (
            Path(description_rules) if description_rules else base / "description_rules.csv"
        )
        self.classification_rules_path = (
            Path(classification_rules)
            if classification_rules
            else base / "classification_rules.csv"
        )
        self.counterparties_path = (
            Path(counterparties) if counterparties else base / "counterparties.csv"
        )

        # Legacy dicts used by map_description
        self.raw_to_mean: Dict[str, str] = {}
        self.meaning_to_col: Dict[str, str] = {}

        # Sprint 1 structures
        self.description_rules: List[DescriptionRule] = []
        self.classification_rules: Dict[str, ClassificationRule] = {}
        self.counterparties: Dict[str, Dict[str, str]] = {}
        self.using_sprint1_csvs = False

        self._load_mappings()

    def _discovery_base(self) -> Path:
        for path in (self.raw_to_meaning_path, self.meaning_to_column_path):
            if path is not None:
                return path.parent
        return Path(".")

    # ----------------------------------------------------------
    def _load_mappings(self) -> None:
        if (
            self.description_rules_path.exists()
            and self.classification_rules_path.exists()
        ):
            self._load_sprint1_csvs()
            self.using_sprint1_csvs = True
            if self.debug:
                print(
                    f"📘 Using Sprint 1 CSVs: {self.description_rules_path.name}, "
                    f"{self.classification_rules_path.name}"
                )
            return

        self._load_legacy_csvs()
        if self.debug:
            print("📘 Using legacy map_raw_to_meaning / map_meaning_to_column CSVs")

    def _load_sprint1_csvs(self) -> None:
        self.description_rules = []
        with open(self.description_rules_path, "r", encoding="utf-8-sig") as f:
            for row_num, row in enumerate(csv.DictReader(f), start=2):
                pattern = (row.get("pattern") or "").strip()
                meaning = (row.get("meaning") or "").strip()
                if not pattern:
                    continue
                priority_raw = row.get("priority")
                try:
                    priority = int(str(priority_raw).strip()) if str(priority_raw or "").strip() else 100
                except ValueError:
                    print(
                        f"⚠️  {self.description_rules_path.name}:{row_num}: "
                        f"invalid priority {priority_raw!r} for {pattern!r}; using 100"
                    )
                    priority = 100
                self.description_rules.append(
                    DescriptionRule(
                        pattern=pattern.lower(),
                        meaning=meaning,
                        counterparty=(row.get("counterparty") or "").strip(),
                        match_type=(row.get("match_type") or "CONTAINS").strip().upper(),
                        priority=priority,
                        review_required=_as_bool(row.get("review_required")),
                    )
                )
        # Higher priority first, then longer patterns (more specific)
        self.description_rules.sort(key=lambda r: (-r.priority, -len(r.pattern)))

        self.classification_rules = {}
        with open(self.classification_rules_path, "r", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                meaning = (row.get("meaning") or "").strip()
                if not meaning:
                    continue
                biz = _safe_int(row.get("business_percentage"), 100)
                rule = ClassificationRule(
                    meaning=meaning,
                    bookkeeping_category=(row.get("bookkeeping_category") or "").strip(),
                    transaction_type=(row.get("transaction_type") or "").strip(),
                    ledger_account=(row.get("ledger_account") or "").strip(),
                    business_percentage=biz,
                    review_required=_as_bool(row.get("review_required")),
                )
                self.classification_rules[meaning.lower()] = rule

        # Populate legacy dicts so map_description behaviour is unchanged
        self.raw_to_mean = {r.pattern: r.meaning for r in self.description_rules}
        self.meaning_to_col = {
            m: r.bookkeeping_category for m, r in self.classification_rules.items()
        }

        self.counterparties = {}
        if self.counterparties_path.exists():
            with open(self.counterparties_path, "r", encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    name = (row.get("name") or "").strip()
                    if name:
                        self.counterparties[name.lower()] = {
                            "name": name,
                            "type": (row.get("type") or "").strip(),
                            "phone": (row.get("phone") or "").strip(),
                            "email": (row.get("email") or "").strip(),
                            "notes": (row.get("notes") or "").strip(),
                        }

    def _load_legacy_csvs(self) -> None:
        def load_csv(path: Path | None) -> Dict[str, str]:
            if path is None or not path.exists():
                if path is not None:
                    print(f"⚠️ Mapping file not found: {path}")
                return {}
            mapping: Dict[str, str] = {}
            with open(path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                fields = list(reader.fieldnames or [])
                if len(fields) < 2:
                    return {}
                key_field, val_field = fields[0], fields[1]
                for row in reader:
                    mapping[row[key_field].strip().lower()] = row[val_field].strip()
            return mapping

        self.raw_to_mean = load_csv(self.raw_to_meaning_path)
        self.meaning_to_col = load_csv(self.meaning_to_column_path)
        self.description_rules = [
            DescriptionRule(pattern=k, meaning=v)
            for k, v in self.raw_to_mean.items()
        ]
        self.classification_rules = {
            m: ClassificationRule(meaning=m, bookkeeping_category=col)
            for m, col in self.meaning_to_col.items()
        }

    # ----------------------------------------------------------
    def normalize(self, desc: str) -> str:
        """Return a fully normalised description suitable for mapping."""
        d = desc.strip().lower()

        d = re.sub(r"\b(posc?)(\d{1,2}[a-z]{3})\b", r"\1<>", d)
        d = re.sub(r"\batm\d{1,2}[a-z]{3}\b", "atm", d)
        d = re.sub(
            r"\batm\b(?:\s*[a-z0-9]{2,20})*",
            "atm <>",
            d,
            flags=re.IGNORECASE,
        )
        d = re.sub(r"\batmd\b", "atmd", d)
        d = re.sub(
            r"\batmd\b(?:\s*\d{1,2}[a-z]{3})?(?:\s*[a-z]{2,10})?(?:\s*\d{3,})?",
            "atmd <>",
            d,
            flags=re.IGNORECASE,
        )
        d = re.sub(r"(ck/bk gov duty)\s+\d+", r"\1", d)
        d = re.sub(r"\b(h\d{5}expense)\w*", r"\1", d)
        d = re.sub(r"\b(revcom)\w*", r"\1", d)
        d = re.sub(r"\s+", " ", d).strip()
        d = re.sub(
            r"\bp\d{4}([a-z]{2})\b\s*\d+(?:\.\d+)?@\d+(?:\.\d+)?",
            r"p<>\1 <>@<>",
            d,
        )
        d = re.sub(
            r"\bp\d{4}([a-z]{2})\b\s*\d+(?:\.\d+)?@\d+(?:\.\d+)?",
            r"p<>\1 <>@<>",
            d,
        )
        return d

    def _match_description_rule(self, norm: str) -> Optional[DescriptionRule]:
        for rule in self.description_rules:
            mt = rule.match_type
            if mt == "EXACT":
                if norm == rule.pattern:
                    return rule
            elif mt == "NORMALISED":
                if norm == rule.pattern:
                    return rule
            elif mt == "REGEX":
                if re.search(rule.pattern, norm):
                    return rule
            else:  # CONTAINS (default)
                if rule.pattern in norm:
                    return rule
        return None

    def classify(self, raw_desc: str) -> ClassificationResult:
        """Full Sprint 1 classification (meaning, category, type, ledger, review)."""
        norm = self.normalize(raw_desc)
        desc_rule = self._match_description_rule(norm)

        if desc_rule:
            meaning = desc_rule.meaning
            counterparty = desc_rule.counterparty
            matched = desc_rule.pattern
            review = desc_rule.review_required
            reason = "description rule flagged for review" if review else ""
        else:
            meaning = norm
            counterparty = ""
            matched = ""
            review = True
            reason = "no description rule matched"

        class_rule = self.classification_rules.get(meaning.lower())
        if class_rule:
            category = class_rule.bookkeeping_category or "Drawings"
            ttype = class_rule.transaction_type
            ledger = class_rule.ledger_account
            biz = class_rule.business_percentage
            if class_rule.review_required:
                review = True
                if reason:
                    reason = f"{reason}; classification review"
                else:
                    reason = "classification rule flagged for review"
        else:
            category = "Drawings"
            ttype = ""
            ledger = ""
            biz = 100
            review = True
            if reason:
                reason = f"{reason}; no classification rule for meaning"
            else:
                reason = f"no classification rule for meaning {meaning!r}"

        return ClassificationResult(
            normalised_description=norm,
            meaningful_description=meaning,
            counterparty=counterparty,
            bookkeeping_category=category,
            transaction_type=ttype,
            ledger_account=ledger,
            business_percentage=biz,
            review_required=review,
            review_reason=reason,
            matched_pattern=matched,
        )

    def map_description(self, raw_desc: str) -> Tuple[str, str]:
        """
        Legacy API: raw description → (meaning, spreadsheet / bookkeeping column).
        Preserved for ODS continuity.
        """
        result = self.classify(raw_desc)
        if self.debug:
            print("")
        return result.meaningful_description, result.bookkeeping_category

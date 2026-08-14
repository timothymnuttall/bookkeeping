#!/usr/bin/env python3
"""
csv_db_sync.py
--------------
Sync Sprint 1 year CSVs into SQLite master / rule tables.

Sources (same collateral folder as TransactionMapper):
  counterparties.csv
  classification_rules.csv
  description_rules.csv

Targets:
  counterparties
  bookkeeping_categories
  transaction_types / ledger_accounts (ensure codes exist)
  description_mapping_rules  (full replace from CSV)
"""

from __future__ import annotations

import argparse
import csv
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

try:
    from .sqlite_writer import SQLiteWriter
except (ImportError, ModuleNotFoundError):
    from sqlite_writer import SQLiteWriter

COUNTERPARTY_TYPES = frozenset(
    {"SUPPLIER", "CUSTOMER", "AGENT", "BANK", "REVENUE", "OWNER", "EMPLOYER", "OTHER"}
)
MATCH_TYPES = frozenset({"EXACT", "NORMALISED", "CONTAINS", "REGEX"})


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _truthy(val) -> bool:
    return str(val or "").strip().lower() in {"1", "true", "yes", "y", "t"}


def _safe_int(val, default: int = 100) -> int:
    try:
        return int(str(val).strip())
    except (TypeError, ValueError):
        return default


def _category_code(name: str) -> str:
    return (name or "").strip().lower().replace(" ", "_")[:64] or "unknown"


def _guess_ledger_type(code: str) -> Tuple[str, str]:
    """Heuristic account_type / normal_balance for stub ledger rows."""
    try:
        n = int(str(code).strip())
    except ValueError:
        return "EXPENSE", "DEBIT"
    if 1000 <= n < 2000:
        return "ASSET", "DEBIT"
    if 2000 <= n < 3000:
        return "LIABILITY", "CREDIT"
    if 3000 <= n < 4000:
        return "CAPITAL", "CREDIT" if n < 3200 else "DEBIT"
    if 4000 <= n < 5000:
        return "INCOME", "CREDIT"
    if 5000 <= n < 6000:
        return "COST_OF_SALES", "DEBIT"
    return "EXPENSE", "DEBIT"


@dataclass
class SyncStats:
    counterparties: int = 0
    categories: int = 0
    transaction_types: int = 0
    ledger_accounts: int = 0
    description_rules: int = 0

    def summary(self) -> str:
        return (
            f"counterparties={self.counterparties}, "
            f"categories={self.categories}, "
            f"types={self.transaction_types}, "
            f"ledgers={self.ledger_accounts}, "
            f"description_rules={self.description_rules}"
        )


class RulesCsvSync:
    """Load year rule CSVs into SQLite."""

    def __init__(self, store: SQLiteWriter, collateral_dir: Path, debug: bool = False):
        self.store = store
        self.collateral_dir = Path(collateral_dir)
        self.debug = debug
        self.conn = store.conn

    def _log(self, msg: str) -> None:
        if self.debug:
            print(f"[RulesCsvSync] {msg}")

    def sync(self) -> SyncStats:
        stats = SyncStats()
        counterparties_path = self.collateral_dir / "counterparties.csv"
        classification_path = self.collateral_dir / "classification_rules.csv"
        description_path = self.collateral_dir / "description_rules.csv"

        if not classification_path.exists() or not description_path.exists():
            raise FileNotFoundError(
                f"Need classification_rules.csv and description_rules.csv in "
                f"{self.collateral_dir}"
            )

        cur = self.conn.cursor()
        cur.execute("BEGIN;")
        try:
            if counterparties_path.exists():
                stats.counterparties = self._sync_counterparties(counterparties_path)
            else:
                self._log(f"No counterparties.csv in {self.collateral_dir}")

            class_by_meaning = self._load_classification(classification_path)
            stats.categories = self._sync_categories(class_by_meaning)
            stats.transaction_types = self._ensure_transaction_types(class_by_meaning)
            stats.ledger_accounts = self._ensure_ledgers(class_by_meaning)
            stats.description_rules = self._sync_description_rules(
                description_path, class_by_meaning
            )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        self._log(stats.summary())
        return stats

    # ------------------------------------------------------------------
    def _sync_counterparties(self, path: Path) -> int:
        cur = self.conn.cursor()
        n = 0
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                name = (row.get("name") or "").strip()
                if not name:
                    continue
                ctype = (row.get("type") or row.get("counterparty_type") or "OTHER").strip().upper()
                if ctype not in COUNTERPARTY_TYPES:
                    ctype = "OTHER"
                phone = (row.get("phone") or "").strip() or None
                email = (row.get("email") or "").strip() or None
                notes = (row.get("notes") or "").strip() or None

                existing = cur.execute(
                    "SELECT id FROM counterparties WHERE name = ? COLLATE NOCASE",
                    (name,),
                ).fetchone()
                if existing:
                    cur.execute(
                        """
                        UPDATE counterparties
                        SET counterparty_type = ?, phone = ?, email = ?, notes = ?,
                            active = 1
                        WHERE id = ?
                        """,
                        (ctype, phone, email, notes, existing["id"]),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO counterparties
                            (counterparty_uuid, name, counterparty_type, phone, email, notes)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (str(uuid.uuid4()), name, ctype, phone, email, notes),
                    )
                n += 1
        return n

    def _load_classification(self, path: Path) -> Dict[str, dict]:
        by_meaning: Dict[str, dict] = {}
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                meaning = (row.get("meaning") or "").strip()
                if not meaning:
                    continue
                by_meaning[meaning.lower()] = {
                    "meaning": meaning,
                    "bookkeeping_category": (row.get("bookkeeping_category") or "").strip(),
                    "transaction_type": (row.get("transaction_type") or "").strip().upper(),
                    "ledger_account": (row.get("ledger_account") or "").strip(),
                    "business_percentage": _safe_int(row.get("business_percentage"), 100),
                    "review_required": _truthy(row.get("review_required")),
                }
        return by_meaning

    def _sync_categories(self, class_by_meaning: Dict[str, dict]) -> int:
        cur = self.conn.cursor()
        names = sorted(
            {
                r["bookkeeping_category"]
                for r in class_by_meaning.values()
                if r["bookkeeping_category"]
            }
        )
        for name in names:
            code = _category_code(name)
            existing = cur.execute(
                "SELECT id FROM bookkeeping_categories WHERE code = ? OR name = ? COLLATE NOCASE",
                (code, name),
            ).fetchone()
            if existing:
                cur.execute(
                    "UPDATE bookkeeping_categories SET name = ?, active = 1 WHERE id = ?",
                    (name, existing["id"]),
                )
            else:
                cur.execute(
                    "INSERT INTO bookkeeping_categories (code, name) VALUES (?, ?)",
                    (code, name),
                )
        return len(names)

    def _ensure_transaction_types(self, class_by_meaning: Dict[str, dict]) -> int:
        cur = self.conn.cursor()
        codes = sorted(
            {
                r["transaction_type"]
                for r in class_by_meaning.values()
                if r["transaction_type"]
            }
        )
        added = 0
        for code in codes:
            row = cur.execute(
                "SELECT id FROM transaction_types WHERE code = ?", (code,)
            ).fetchone()
            if row:
                continue
            cur.execute(
                """
                INSERT INTO transaction_types (code, name, affects_profit_loss)
                VALUES (?, ?, 0)
                """,
                (code, code.replace("_", " ").title()),
            )
            added += 1
        return added

    def _ensure_ledgers(self, class_by_meaning: Dict[str, dict]) -> int:
        cur = self.conn.cursor()
        codes = sorted(
            {
                r["ledger_account"]
                for r in class_by_meaning.values()
                if r["ledger_account"]
            }
        )
        added = 0
        for code in codes:
            row = cur.execute(
                "SELECT id FROM ledger_accounts WHERE account_code = ?", (code,)
            ).fetchone()
            if row:
                continue
            atype, bal = _guess_ledger_type(code)
            cur.execute(
                """
                INSERT INTO ledger_accounts
                    (account_code, account_name, account_type, normal_balance)
                VALUES (?, ?, ?, ?)
                """,
                (code, f"Account {code}", atype, bal),
            )
            added += 1
        return added

    def _lookup_counterparty_id(self, name: str) -> Optional[int]:
        name = (name or "").strip()
        if not name:
            return None
        cur = self.conn.cursor()
        row = cur.execute(
            "SELECT id FROM counterparties WHERE name = ? COLLATE NOCASE",
            (name,),
        ).fetchone()
        if row:
            return int(row["id"])
        # Auto-create from description rule if missing in counterparties.csv
        cur.execute(
            """
            INSERT INTO counterparties (counterparty_uuid, name, counterparty_type)
            VALUES (?, ?, 'OTHER')
            """,
            (str(uuid.uuid4()), name),
        )
        return int(cur.lastrowid)

    def _lookup_category_id(self, name: str) -> Optional[int]:
        name = (name or "").strip()
        if not name:
            return None
        code = _category_code(name)
        row = self.conn.execute(
            "SELECT id FROM bookkeeping_categories WHERE code = ? OR name = ? COLLATE NOCASE",
            (code, name),
        ).fetchone()
        return int(row["id"]) if row else None

    def _lookup_type_id(self, code: str) -> Optional[int]:
        code = (code or "").strip().upper()
        if not code:
            return None
        row = self.conn.execute(
            "SELECT id FROM transaction_types WHERE code = ?", (code,)
        ).fetchone()
        return int(row["id"]) if row else None

    def _lookup_ledger_id(self, code: str) -> Optional[int]:
        code = (code or "").strip()
        if not code:
            return None
        row = self.conn.execute(
            "SELECT id FROM ledger_accounts WHERE account_code = ?", (code,)
        ).fetchone()
        return int(row["id"]) if row else None

    def _sync_description_rules(
        self, path: Path, class_by_meaning: Dict[str, dict]
    ) -> int:
        """Replace description_mapping_rules from description_rules.csv."""
        cur = self.conn.cursor()
        cur.execute("DELETE FROM description_mapping_rules")
        now = _utcnow()
        n = 0
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                pattern = (row.get("pattern") or "").strip()
                meaning = (row.get("meaning") or "").strip()
                if not pattern or not meaning:
                    continue
                match_type = (row.get("match_type") or "CONTAINS").strip().upper()
                if match_type not in MATCH_TYPES:
                    match_type = "CONTAINS"
                priority = _safe_int(row.get("priority"), 100)
                review_required = _truthy(row.get("review_required"))
                counterparty_name = (row.get("counterparty") or "").strip()

                class_row = class_by_meaning.get(meaning.lower(), {})
                category = class_row.get("bookkeeping_category") or ""
                ttype = class_row.get("transaction_type") or ""
                ledger = class_row.get("ledger_account") or ""
                if class_row.get("review_required"):
                    review_required = True

                cur.execute(
                    """
                    INSERT INTO description_mapping_rules (
                        pattern, match_type, meaningful_description,
                        counterparty_id, category_id, transaction_type_id,
                        ledger_account_id, priority, active, review_required,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                    """,
                    (
                        pattern,
                        match_type,
                        meaning,
                        self._lookup_counterparty_id(counterparty_name),
                        self._lookup_category_id(category),
                        self._lookup_type_id(ttype),
                        self._lookup_ledger_id(ledger),
                        priority,
                        1 if review_required else 0,
                        now,
                        now,
                    ),
                )
                n += 1
        return n


def collateral_dir_from_parser_maps(map_raw_to_meaning: Optional[Path]) -> Optional[Path]:
    if not map_raw_to_meaning:
        return None
    return Path(map_raw_to_meaning).parent


def main() -> None:
    ap = argparse.ArgumentParser(description="Sync year rule CSVs into SQLite.")
    ap.add_argument("--db", required=True, type=Path, help="SQLite database path")
    ap.add_argument(
        "--collateral",
        required=True,
        type=Path,
        help="Year collateral dir containing Sprint 1 CSVs",
    )
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    store = SQLiteWriter(args.db, debug=args.debug)
    try:
        stats = RulesCsvSync(store, args.collateral, debug=args.debug).sync()
        print(f"✅ Rules synced → {args.db} ({stats.summary()})")
    finally:
        store.close()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
sqlite_writer.py
----------------
SQLite store for frozen Transaction objects (MVP schema v2).

Write path: parse → ``write_year``.
Read path: ``load_year`` / ``load_year_as_manager`` → ODSWriter (source of truth).

Schema: ``sqlite_schema.py``. Money as integer cents.
"""

from __future__ import annotations

import hashlib
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

try:
    from .sqlite_schema import (
        DDL,
        DDL_V3,
        LEDGER_ACCOUNT_SEEDS,
        SCHEMA_VERSION,
        TRANSACTION_TYPE_SEEDS,
    )
    from .transaction import Transaction
    from .transaction_manager import TransactionManager
except (ImportError, ModuleNotFoundError):
    from sqlite_schema import (
        DDL,
        DDL_V3,
        LEDGER_ACCOUNT_SEEDS,
        SCHEMA_VERSION,
        TRANSACTION_TYPE_SEEDS,
    )
    from transaction import Transaction
    from transaction_manager import TransactionManager


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def euros_to_cents(amount: float) -> int:
    return int(round(float(amount) * 100))


def cents_to_euros(cents: int) -> float:
    return round(int(cents) / 100.0, 2)


# Stable namespace for content-addressed transaction ids (re-runs must not duplicate)
_TXN_UUID_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")  # URL namespace


def stable_transaction_uuid(
    *,
    transaction_date: str,
    amount_cents: int,
    direction: str,
    raw_description: str,
    source_document: str = "",
    source_page: Optional[int] = None,
    occurrence: int = 0,
) -> str:
    """
    Deterministic id so re-parsing the same bank line upserts instead of inserting.

    ``occurrence`` distinguishes true same-day duplicates (e.g. two €30 lottery
    tickets) by order within the import batch (0, 1, 2, …).
    """
    page = -1 if source_page is None else int(source_page)
    payload = "|".join(
        [
            (transaction_date or "").strip(),
            str(int(amount_cents)),
            (direction or "").strip().upper(),
            (raw_description or "").strip(),
            (source_document or "").strip(),
            str(page),
            str(int(occurrence)),
        ]
    )
    return str(uuid.uuid5(_TXN_UUID_NS, f"bookkeeping:txn:{payload}"))


class SQLiteWriter:
    def __init__(self, db_path: Path, debug: bool = False) -> None:
        self.db_path = Path(db_path)
        self.debug = debug
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.execute("PRAGMA journal_mode = WAL;")
        self._log(f"Connected to SQLite DB at {self.db_path}")
        self._ensure_schema()

    def _log(self, msg: str) -> None:
        if self.debug:
            print(f"[SQLiteWriter] {msg}")

    # ----------------------------------------------------------
    def _ensure_schema(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_versions'"
        )
        has_versions = cur.fetchone() is not None

        current = 0
        if has_versions:
            row = cur.execute(
                "SELECT MAX(version) AS v FROM schema_versions"
            ).fetchone()
            current = int(row["v"] or 0) if row else 0

        # Phase-1 archive table without uuid → rename aside
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='transactions'"
        )
        if cur.fetchone():
            cols = {
                r[1]
                for r in cur.execute("PRAGMA table_info(transactions)").fetchall()
            }
            if "transaction_uuid" not in cols:
                self._log("Renaming legacy transactions → transactions_v1_legacy")
                cur.execute(
                    "ALTER TABLE transactions RENAME TO transactions_v1_legacy"
                )
                self.conn.commit()

        if current < 2:
            self._log("Applying schema version 2 (cash MVP)")
            self.conn.executescript(DDL)
            self._seed_lookups()
            cur.execute(
                "INSERT OR IGNORE INTO schema_versions (version, applied_at, notes) "
                "VALUES (?, ?, ?)",
                (2, _utcnow(), "MVP nine tables + frozen Transaction 1:1 store"),
            )
            self.conn.commit()
            current = 2

        if current < 3:
            self._log("Applying schema version 3 (journal scaffolding)")
            self.conn.executescript(DDL_V3)
            self._seed_lookups()
            cur.execute(
                "INSERT OR IGNORE INTO schema_versions (version, applied_at, notes) "
                "VALUES (?, ?, ?)",
                (3, _utcnow(), "accounting_periods + journal_entries/lines"),
            )
            self.conn.commit()
        else:
            self._log(f"Schema already at version {max(current, SCHEMA_VERSION)}")

    def _seed_lookups(self) -> None:
        cur = self.conn.cursor()
        for code, name, affects in TRANSACTION_TYPE_SEEDS:
            cur.execute(
                """
                INSERT OR IGNORE INTO transaction_types
                    (code, name, affects_profit_loss)
                VALUES (?, ?, ?)
                """,
                (code, name, affects),
            )
        for code, name, atype, bal in LEDGER_ACCOUNT_SEEDS:
            cur.execute(
                """
                INSERT OR IGNORE INTO ledger_accounts
                    (account_code, account_name, account_type, normal_balance)
                VALUES (?, ?, ?, ?)
                """,
                (code, name, atype, bal),
            )
        self.conn.commit()

    # ----------------------------------------------------------
    def _get_or_create_counterparty(self, name: str) -> Optional[int]:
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
        cur.execute(
            """
            INSERT INTO counterparties (counterparty_uuid, name, counterparty_type)
            VALUES (?, ?, ?)
            """,
            (str(uuid.uuid4()), name, "OTHER"),
        )
        return int(cur.lastrowid)

    def _get_or_create_category(self, category: str) -> Optional[int]:
        category = (category or "").strip()
        if not category:
            return None
        code = category.lower().replace(" ", "_")[:64]
        cur = self.conn.cursor()
        row = cur.execute(
            "SELECT id FROM bookkeeping_categories WHERE code = ? OR name = ? COLLATE NOCASE",
            (code, category),
        ).fetchone()
        if row:
            return int(row["id"])
        cur.execute(
            """
            INSERT INTO bookkeeping_categories (code, name)
            VALUES (?, ?)
            """,
            (code, category),
        )
        return int(cur.lastrowid)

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

    def _get_or_create_source_document(self, filename: str) -> Optional[int]:
        filename = (filename or "").strip()
        if not filename:
            return None
        path = Path(filename)
        name = path.name
        try:
            digest = (
                hashlib.sha256(path.read_bytes()).hexdigest()
                if path.is_file()
                else hashlib.sha256(name.encode("utf-8")).hexdigest()
            )
        except OSError:
            digest = hashlib.sha256(name.encode("utf-8")).hexdigest()

        cur = self.conn.cursor()
        row = cur.execute(
            "SELECT id FROM source_documents WHERE file_hash = ? OR filename = ?",
            (digest, name),
        ).fetchone()
        if row:
            return int(row["id"])
        cur.execute(
            """
            INSERT INTO source_documents
                (document_uuid, filename, file_hash, imported_at)
            VALUES (?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), name, digest, _utcnow()),
        )
        return int(cur.lastrowid)

    # ----------------------------------------------------------
    def _txn_to_params(self, txn: Transaction) -> tuple:
        now = _utcnow()
        bal_cents = (
            euros_to_cents(txn.balance) if txn.balance is not None else None
        )
        return (
            txn.transaction_uuid,
            txn.date_str,
            txn.get_year(),
            txn.get_month(),
            txn.get_day(),
            euros_to_cents(txn.amount),
            txn.direction,
            txn.raw_description or "",
            txn.normalised_description or "",
            txn.meaningful_description or "",
            txn.bookkeeping_category or "",
            txn.counterparty or "",
            txn.transaction_type or "",
            txn.ledger_account or "",
            txn.capital_or_revenue or "UNKNOWN",
            int(txn.business_percentage),
            txn.review_status,
            1 if txn.review_required else 0,
            txn.review_reason or "",
            txn.notes or "",
            txn.source_document or "",
            txn.source_page,
            txn.confidence,
            bal_cents,
            txn.mapped_to_column or txn.bookkeeping_category or "",
            self._get_or_create_counterparty(txn.counterparty),
            self._get_or_create_category(
                txn.bookkeeping_category or txn.mapped_to_column
            ),
            self._lookup_ledger_id(txn.ledger_account),
            self._lookup_type_id(txn.transaction_type),
            self._get_or_create_source_document(txn.source_document),
            now,
            now,
        )

    # ----------------------------------------------------------
    def assign_stable_uuids(self, transactions: List[Transaction]) -> None:
        """Overwrite ``transaction_uuid`` with content-addressed ids (in place)."""
        from collections import defaultdict

        seen: dict[tuple, int] = defaultdict(int)
        for txn in transactions:
            key = (
                txn.date_str,
                euros_to_cents(txn.amount),
                txn.direction,
                (txn.raw_description or "").strip(),
                (txn.source_document or "").strip(),
                txn.source_page if txn.source_page is not None else -1,
            )
            occ = seen[key]
            seen[key] += 1
            txn.transaction_uuid = stable_transaction_uuid(
                transaction_date=txn.date_str,
                amount_cents=key[1],
                direction=txn.direction,
                raw_description=key[3],
                source_document=key[4],
                source_page=None if key[5] == -1 else key[5],
                occurrence=occ,
            )

    # ----------------------------------------------------------
    def write_year(self, tm: TransactionManager, year: int) -> int:
        """
        Upsert all transactions for ``year`` by stable ``transaction_uuid``.

        Re-runs replace prior rows for that year: orphans (old random UUIDs
        from earlier buggy imports) are deleted. Returns rows written.
        """
        transactions: List[Transaction] = tm.get_transactions_for_year(year)
        self._log(f"Archiving {len(transactions)} transactions for year {year}")

        if not transactions:
            # Clear year if re-import found nothing (avoid leaving stale copies)
            self.conn.execute("DELETE FROM transactions WHERE year = ?", (year,))
            self.conn.commit()
            return 0

        self.assign_stable_uuids(transactions)
        batch_uuids = [txn.transaction_uuid for txn in transactions]

        sql = """
            INSERT INTO transactions (
                transaction_uuid, transaction_date, year, month, day,
                amount_cents, direction, raw_description, normalised_description,
                meaningful_description, bookkeeping_category, counterparty,
                transaction_type, ledger_account, capital_or_revenue,
                business_percentage, review_status, review_required,
                review_reason, notes, source_document, source_page,
                confidence, balance_cents, mapped_to_column,
                counterparty_id, category_id, ledger_account_id,
                transaction_type_id, source_document_id,
                created_at, updated_at
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(transaction_uuid) DO UPDATE SET
                transaction_date = excluded.transaction_date,
                year = excluded.year,
                month = excluded.month,
                day = excluded.day,
                amount_cents = excluded.amount_cents,
                direction = excluded.direction,
                raw_description = excluded.raw_description,
                normalised_description = excluded.normalised_description,
                meaningful_description = excluded.meaningful_description,
                bookkeeping_category = excluded.bookkeeping_category,
                counterparty = excluded.counterparty,
                transaction_type = excluded.transaction_type,
                ledger_account = excluded.ledger_account,
                capital_or_revenue = excluded.capital_or_revenue,
                business_percentage = excluded.business_percentage,
                review_status = excluded.review_status,
                review_required = excluded.review_required,
                review_reason = excluded.review_reason,
                notes = excluded.notes,
                source_document = excluded.source_document,
                source_page = excluded.source_page,
                confidence = excluded.confidence,
                balance_cents = excluded.balance_cents,
                mapped_to_column = excluded.mapped_to_column,
                counterparty_id = excluded.counterparty_id,
                category_id = excluded.category_id,
                ledger_account_id = excluded.ledger_account_id,
                transaction_type_id = excluded.transaction_type_id,
                source_document_id = excluded.source_document_id,
                updated_at = excluded.updated_at
        """

        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            for txn in transactions:
                cur.execute(sql, self._txn_to_params(txn))
            # Drop prior-run duplicates / stale UUIDs for this year
            placeholders = ",".join("?" * len(batch_uuids))
            cur.execute(
                f"DELETE FROM transactions WHERE year = ? AND transaction_uuid NOT IN ({placeholders})",
                [year, *batch_uuids],
            )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        self._log(f"Wrote {len(transactions)} transactions to {self.db_path}")
        return len(transactions)

    def load_transaction(self, transaction_uuid: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM transactions WHERE transaction_uuid = ?",
            (transaction_uuid,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def row_to_transaction(row: sqlite3.Row | dict) -> Transaction:
        """Rebuild a frozen Transaction from a ``transactions`` table row."""
        d = dict(row)
        bal = d.get("balance_cents")
        return Transaction(
            date=d["transaction_date"],
            amount=cents_to_euros(d["amount_cents"]),
            direction=d["direction"],
            raw_description=d.get("raw_description") or "",
            normalised_description=d.get("normalised_description") or "",
            meaningful_description=d.get("meaningful_description") or "",
            bookkeeping_category=d.get("bookkeeping_category") or "",
            counterparty=d.get("counterparty") or "",
            transaction_type=d.get("transaction_type") or "",
            ledger_account=d.get("ledger_account") or "",
            capital_or_revenue=d.get("capital_or_revenue") or "UNKNOWN",
            business_percentage=int(d.get("business_percentage") or 100),
            review_status=d.get("review_status") or "UNREVIEWED",
            review_required=bool(d.get("review_required")),
            review_reason=d.get("review_reason") or "",
            notes=d.get("notes") or "",
            source_document=d.get("source_document") or "",
            source_page=d.get("source_page"),
            transaction_uuid=d["transaction_uuid"],
            confidence=d.get("confidence"),
            balance=cents_to_euros(bal) if bal is not None else None,
            mapped_to_column=d.get("mapped_to_column")
            or d.get("bookkeeping_category")
            or "",
        )

    def load_year(self, year: int) -> List[Transaction]:
        """Load all transactions for ``year``, ordered by date then id."""
        rows = self.conn.execute(
            """
            SELECT * FROM transactions
            WHERE year = ?
            ORDER BY transaction_date, id
            """,
            (year,),
        ).fetchall()
        txns = [self.row_to_transaction(r) for r in rows]
        self._log(f"Loaded {len(txns)} transactions for year {year}")
        return txns

    def load_year_as_manager(self, year: int) -> TransactionManager:
        """Return a TransactionManager populated from SQLite for ``year``."""
        tm = TransactionManager()
        for txn in self.load_year(year):
            tm.add_transaction(txn)
        return tm

    def count_year(self, year: int) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM transactions WHERE year = ?",
            (year,),
        ).fetchone()
        return int(row["n"]) if row else 0

    # ----------------------------------------------------------
    # Stage 1 journals
    # ----------------------------------------------------------
    def ensure_accounting_period(self, year: int) -> int:
        """Insert default calendar period for ``year`` if missing; return id."""
        try:
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.period import default_period_for_year

        period = default_period_for_year(year)
        cur = self.conn.cursor()
        row = cur.execute(
            "SELECT id FROM accounting_periods WHERE label = ?",
            (period.label,),
        ).fetchone()
        if row:
            return int(row["id"])
        cur.execute(
            """
            INSERT INTO accounting_periods (
                label, start_date, end_date, tax_year,
                trade_name, accounting_basis, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                period.label,
                period.start_date.isoformat(),
                period.end_date.isoformat(),
                period.tax_year,
                period.trade_name,
                period.accounting_basis,
                period.status,
                _utcnow(),
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def post_journals_for_year(
        self,
        year: int,
        *,
        locked_only: bool = False,
        replace: bool = True,
    ) -> dict:
        """
        Build and persist cash journals for bank transactions in ``year``.

        By default posts AUTO_CLASSIFIED as DRAFT (scaffolding). Use
        ``locked_only=True`` to restrict to LOCKED rows.
        """
        try:
            from .accounts.poster import JournalPoster
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.poster import JournalPoster
            from accounts.period import default_period_for_year

        period_id = self.ensure_accounting_period(year)
        period = default_period_for_year(year)
        txns = self.load_year(year)
        result = JournalPoster(period=period).build_entries(
            txns, locked_only=locked_only, allow_draft=not locked_only
        )

        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            if replace:
                # Keep YE / manual journals (source uuid ye-…); only rebuild cash
                cur.execute(
                    """
                    DELETE FROM journal_lines WHERE journal_entry_id IN (
                        SELECT id FROM journal_entries
                        WHERE period_id = ?
                          AND source_transaction_uuid NOT LIKE 'ye-%'
                    )
                    """,
                    (period_id,),
                )
                cur.execute(
                    """
                    DELETE FROM journal_entries
                    WHERE period_id = ?
                      AND source_transaction_uuid NOT LIKE 'ye-%'
                    """,
                    (period_id,),
                )

            now = _utcnow()
            for entry in result.entries:
                cur.execute(
                    """
                    INSERT INTO journal_entries (
                        entry_uuid, period_id, entry_date, narration,
                        source_transaction_uuid, status, review_required,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.entry_uuid,
                        period_id,
                        entry.entry_date,
                        entry.narration,
                        entry.source_transaction_uuid,
                        entry.status,
                        1 if entry.review_required else 0,
                        now,
                        now,
                    ),
                )
                entry_id = int(cur.lastrowid)
                for i, line in enumerate(entry.lines, start=1):
                    cur.execute(
                        """
                        INSERT INTO journal_lines (
                            journal_entry_id, line_no, account_code,
                            debit_cents, credit_cents, memo
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry_id,
                            i,
                            line.account_code,
                            line.debit_cents,
                            line.credit_cents,
                            line.memo,
                        ),
                    )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        stats = {
            "period_id": period_id,
            "posted": result.posted,
            "skipped": result.skipped,
            "review_flagged": result.review_flagged,
        }
        self._log(
            f"Posted {stats['posted']} journals for {year} "
            f"(skipped={stats['skipped']}, review={stats['review_flagged']})"
        )
        return stats

    def post_ye_stock_journals(
        self,
        year: int,
        *,
        farming_open: float,
        farming_close: float,
        hit_open: float,
        hit_close: float,
    ) -> dict:
        """
        Replace YE stock movement journals for ``year`` (farming + HIT).

        Does not touch cash bank journals. Uses source uuids ``ye-stock:…``.
        """
        try:
            from .accounts.period import default_period_for_year
            from .accounts.stock_journals import (
                STOCK_MOVEMENT_CODE,
                STOCK_MOVEMENT_NAME,
                YeStockFigures,
                YE_STOCK_SOURCE_PREFIX,
                build_ye_stock_entries,
            )
        except (ImportError, ModuleNotFoundError):
            from accounts.period import default_period_for_year
            from accounts.stock_journals import (
                STOCK_MOVEMENT_CODE,
                STOCK_MOVEMENT_NAME,
                YeStockFigures,
                YE_STOCK_SOURCE_PREFIX,
                build_ye_stock_entries,
            )

        self.ensure_ledger_account(
            STOCK_MOVEMENT_CODE,
            STOCK_MOVEMENT_NAME,
            "COST_OF_SALES",
            "DEBIT",
        )
        period_id = self.ensure_accounting_period(year)
        period = default_period_for_year(year)
        figures = YeStockFigures(
            farming_open=farming_open,
            farming_close=farming_close,
            hit_open=hit_open,
            hit_close=hit_close,
        )
        entries = build_ye_stock_entries(year, figures, period=period)

        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute(
                """
                DELETE FROM journal_lines WHERE journal_entry_id IN (
                    SELECT id FROM journal_entries
                    WHERE period_id = ?
                      AND source_transaction_uuid LIKE ?
                )
                """,
                (period_id, f"{YE_STOCK_SOURCE_PREFIX}%"),
            )
            cur.execute(
                """
                DELETE FROM journal_entries
                WHERE period_id = ?
                  AND source_transaction_uuid LIKE ?
                """,
                (period_id, f"{YE_STOCK_SOURCE_PREFIX}%"),
            )
            now = _utcnow()
            for entry in entries:
                cur.execute(
                    """
                    INSERT INTO journal_entries (
                        entry_uuid, period_id, entry_date, narration,
                        source_transaction_uuid, status, review_required,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.entry_uuid,
                        period_id,
                        entry.entry_date,
                        entry.narration,
                        entry.source_transaction_uuid,
                        entry.status,
                        1 if entry.review_required else 0,
                        now,
                        now,
                    ),
                )
                entry_id = int(cur.lastrowid)
                for i, line in enumerate(entry.lines, start=1):
                    cur.execute(
                        """
                        INSERT INTO journal_lines (
                            journal_entry_id, line_no, account_code,
                            debit_cents, credit_cents, memo
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry_id,
                            i,
                            line.account_code,
                            line.debit_cents,
                            line.credit_cents,
                            line.memo,
                        ),
                    )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        return {
            "period_id": period_id,
            "posted": len(entries),
            "farming_movement_euros": round(farming_close - farming_open, 2),
            "hit_movement_euros": round(hit_close - hit_open, 2),
        }

    def capital_purchase_additions_by_ledger(self, year: int) -> Dict[str, float]:
        """Sum OUT CAPITAL_PURCHASE amounts by ledger_account for ``year``."""
        rows = self.conn.execute(
            """
            SELECT COALESCE(ledger_account, '') AS ledger_account,
                   SUM(amount_cents) AS cents
            FROM transactions
            WHERE year = ?
              AND direction = 'OUT'
              AND UPPER(COALESCE(transaction_type, '')) = 'CAPITAL_PURCHASE'
            GROUP BY 1
            """,
            (year,),
        ).fetchall()
        out: Dict[str, float] = {}
        for r in rows:
            code = (r["ledger_account"] or "").strip() or "1500"
            out[code] = out.get(code, 0.0) + cents_to_euros(int(r["cents"] or 0))
        return out

    def post_ye_fa_journals(
        self,
        year: int,
        *,
        equipment_dep: float,
        motor_dep: float,
        buildings_dep: float = 0.0,
    ) -> dict:
        """
        Replace YE FA depreciation journals for ``year``.

        Does not touch cash or stock journals. Sources ``ye-fa:…``.
        Additions come from bank CAPITAL_PURCHASE journals already posted.
        """
        try:
            from .accounts.fa_journals import (
                DEP_LEDGER_EXTRAS,
                FaClassOpen,
                YE_2024_FA_BASE,
                YE_FA_SOURCE_PREFIX,
                Ye2024FaFigures,
                build_ye_fa_dep_entries,
                with_additions,
            )
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.fa_journals import (
                DEP_LEDGER_EXTRAS,
                FaClassOpen,
                YE_2024_FA_BASE,
                YE_FA_SOURCE_PREFIX,
                Ye2024FaFigures,
                build_ye_fa_dep_entries,
                with_additions,
            )
            from accounts.period import default_period_for_year

        for code, name, atype, bal in DEP_LEDGER_EXTRAS:
            self.ensure_ledger_account(code, name, atype, bal)

        adds = self.capital_purchase_additions_by_ledger(year)
        figures = with_additions(
            YE_2024_FA_BASE,
            equipment_additions=adds.get("1500", 0.0),
            motor_additions=adds.get("1510", 0.0),
            buildings_additions=adds.get("1530", 0.0),
            land_additions=adds.get("1520", 0.0),
        )

        def _dep(cls: FaClassOpen, charge: float) -> FaClassOpen:
            return FaClassOpen(
                label=cls.label,
                cost_code=cls.cost_code,
                accum_code=cls.accum_code,
                open_cost=cls.open_cost,
                open_accum=cls.open_accum,
                dep_charge=charge,
                dep_expense_code=cls.dep_expense_code,
                additions=cls.additions,
                disposals_cost=cls.disposals_cost,
                disposals_accum=cls.disposals_accum,
            )

        figures = Ye2024FaFigures(
            land=figures.land,
            buildings=_dep(figures.buildings, buildings_dep),
            equipment=_dep(figures.equipment, equipment_dep),
            motor=_dep(figures.motor, motor_dep),
        )

        period_id = self.ensure_accounting_period(year)
        period = default_period_for_year(year)
        entries = build_ye_fa_dep_entries(year, figures, period=period)

        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute(
                """
                DELETE FROM journal_lines WHERE journal_entry_id IN (
                    SELECT id FROM journal_entries
                    WHERE period_id = ?
                      AND source_transaction_uuid LIKE ?
                )
                """,
                (period_id, f"{YE_FA_SOURCE_PREFIX}%"),
            )
            cur.execute(
                """
                DELETE FROM journal_entries
                WHERE period_id = ?
                  AND source_transaction_uuid LIKE ?
                """,
                (period_id, f"{YE_FA_SOURCE_PREFIX}%"),
            )
            now = _utcnow()
            for entry in entries:
                cur.execute(
                    """
                    INSERT INTO journal_entries (
                        entry_uuid, period_id, entry_date, narration,
                        source_transaction_uuid, status, review_required,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.entry_uuid,
                        period_id,
                        entry.entry_date,
                        entry.narration,
                        entry.source_transaction_uuid,
                        entry.status,
                        1 if entry.review_required else 0,
                        now,
                        now,
                    ),
                )
                entry_id = int(cur.lastrowid)
                for i, line in enumerate(entry.lines, start=1):
                    cur.execute(
                        """
                        INSERT INTO journal_lines (
                            journal_entry_id, line_no, account_code,
                            debit_cents, credit_cents, memo
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry_id,
                            i,
                            line.account_code,
                            line.debit_cents,
                            line.credit_cents,
                            line.memo,
                        ),
                    )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        return {
            "period_id": period_id,
            "posted": len(entries),
            "equipment_additions": figures.equipment.additions,
            "motor_additions": figures.motor.additions,
            "equipment_dep": equipment_dep,
            "motor_dep": motor_dep,
            "buildings_dep": buildings_dep,
        }

    def opening_balance_euros(self, year: int, account_code: str) -> float:
        """Net opening balance in euros (debit positive) for one account."""
        rows = self.load_opening_balances(year)
        for r in rows:
            if r["account_code"] == account_code:
                return cents_to_euros(
                    int(r["debit_cents"] or 0) - int(r["credit_cents"] or 0)
                )
        return 0.0

    def post_ye_bs_leads_journals(self, year: int) -> dict:
        """Replace YE BS leads journals (debtors / accruals / business loans)."""
        try:
            from .accounts.bs_leads_journals import (
                BS_LEDGER_EXTRAS,
                YE_2024_BS_LEADS,
                YE_BS_SOURCE_PREFIX,
                build_ye_bs_lead_entries,
            )
            from .accounts.openings import (
                ACCRUALS_CODE,
                DEBTORS_CODE,
                LOAN_CU_CODE,
                LOAN_MORTGAGE_CODE,
                LOAN_TERM_CODE,
            )
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.bs_leads_journals import (
                BS_LEDGER_EXTRAS,
                YE_2024_BS_LEADS,
                YE_BS_SOURCE_PREFIX,
                build_ye_bs_lead_entries,
            )
            from accounts.openings import (
                ACCRUALS_CODE,
                DEBTORS_CODE,
                LOAN_CU_CODE,
                LOAN_MORTGAGE_CODE,
                LOAN_TERM_CODE,
            )
            from accounts.period import default_period_for_year

        for code, name, atype, bal in BS_LEDGER_EXTRAS:
            self.ensure_ledger_account(code, name, atype, bal)

        # Liability openings stored as credit → opening_balance_euros is negative
        def _liab_open(code: str) -> float:
            return abs(self.opening_balance_euros(year, code))

        debtors_open = max(0.0, self.opening_balance_euros(year, DEBTORS_CODE))
        entries = build_ye_bs_lead_entries(
            year,
            debtors_open=debtors_open,
            accruals_open=_liab_open(ACCRUALS_CODE),
            term_loan_open=_liab_open(LOAN_TERM_CODE),
            mortgage_open=_liab_open(LOAN_MORTGAGE_CODE),
            cu_loan_open=_liab_open(LOAN_CU_CODE),
            figures=YE_2024_BS_LEADS,
            period=default_period_for_year(year),
        )

        period_id = self.ensure_accounting_period(year)
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute(
                """
                DELETE FROM journal_lines WHERE journal_entry_id IN (
                    SELECT id FROM journal_entries
                    WHERE period_id = ?
                      AND source_transaction_uuid LIKE ?
                )
                """,
                (period_id, f"{YE_BS_SOURCE_PREFIX}%"),
            )
            cur.execute(
                """
                DELETE FROM journal_entries
                WHERE period_id = ?
                  AND source_transaction_uuid LIKE ?
                """,
                (period_id, f"{YE_BS_SOURCE_PREFIX}%"),
            )
            now = _utcnow()
            for entry in entries:
                cur.execute(
                    """
                    INSERT INTO journal_entries (
                        entry_uuid, period_id, entry_date, narration,
                        source_transaction_uuid, status, review_required,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.entry_uuid,
                        period_id,
                        entry.entry_date,
                        entry.narration,
                        entry.source_transaction_uuid,
                        entry.status,
                        1 if entry.review_required else 0,
                        now,
                        now,
                    ),
                )
                entry_id = int(cur.lastrowid)
                for i, line in enumerate(entry.lines, start=1):
                    cur.execute(
                        """
                        INSERT INTO journal_lines (
                            journal_entry_id, line_no, account_code,
                            debit_cents, credit_cents, memo
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry_id,
                            i,
                            line.account_code,
                            line.debit_cents,
                            line.credit_cents,
                            line.memo,
                        ),
                    )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        return {
            "period_id": period_id,
            "posted": len(entries),
            "debtors_close": YE_2024_BS_LEADS.debtors_close,
            "accruals_close": YE_2024_BS_LEADS.accruals_close,
            "loans_cleared": True,
        }

    def post_share_cgt_journals(self, year: int) -> dict:
        """
        Replace DRAFT share / Pershing CGT journals for ``year``.

        Sources ``ye-cgt:{year}:…``. Reclass proceeds off 1400 → capital;
        raise CGT payable vs drawings. Does not touch cash journals.
        """
        try:
            from .accounts.period import default_period_for_year
            from .accounts.share_cgt_journals import (
                CGT_PAYABLE_CODE,
                CGT_PAYABLE_NAME,
                SHARE_CGT_2024,
                YE_CGT_SOURCE_PREFIX,
                build_share_cgt_entries,
            )
        except (ImportError, ModuleNotFoundError):
            from accounts.period import default_period_for_year
            from accounts.share_cgt_journals import (
                CGT_PAYABLE_CODE,
                CGT_PAYABLE_NAME,
                SHARE_CGT_2024,
                YE_CGT_SOURCE_PREFIX,
                build_share_cgt_entries,
            )

        self.ensure_ledger_account(
            CGT_PAYABLE_CODE,
            CGT_PAYABLE_NAME,
            "LIABILITY",
            "CREDIT",
        )
        period_id = self.ensure_accounting_period(year)
        period = default_period_for_year(year)
        fig = SHARE_CGT_2024
        entries = build_share_cgt_entries(year, fig, period=period)

        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute(
                """
                DELETE FROM journal_lines WHERE journal_entry_id IN (
                    SELECT id FROM journal_entries
                    WHERE period_id = ?
                      AND source_transaction_uuid LIKE ?
                )
                """,
                (period_id, f"{YE_CGT_SOURCE_PREFIX}%"),
            )
            cur.execute(
                """
                DELETE FROM journal_entries
                WHERE period_id = ?
                  AND source_transaction_uuid LIKE ?
                """,
                (period_id, f"{YE_CGT_SOURCE_PREFIX}%"),
            )
            now = _utcnow()
            for entry in entries:
                cur.execute(
                    """
                    INSERT INTO journal_entries (
                        entry_uuid, period_id, entry_date, narration,
                        source_transaction_uuid, status, review_required,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.entry_uuid,
                        period_id,
                        entry.entry_date,
                        entry.narration,
                        entry.source_transaction_uuid,
                        entry.status,
                        1 if entry.review_required else 0,
                        now,
                        now,
                    ),
                )
                entry_id = int(cur.lastrowid)
                for i, line in enumerate(entry.lines, start=1):
                    cur.execute(
                        """
                        INSERT INTO journal_lines (
                            journal_entry_id, line_no, account_code,
                            debit_cents, credit_cents, memo
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry_id,
                            i,
                            line.account_code,
                            line.debit_cents,
                            line.credit_cents,
                            line.memo,
                        ),
                    )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        return {
            "period_id": period_id,
            "posted": len(entries),
            "proceeds": fig.proceeds_euros,
            "base_cost": fig.base_cost_euros,
            "gain": fig.chargeable_gain_euros,
            "cgt": fig.cgt_euros,
            "surcharge": fig.late_filing_surcharge_euros,
            "total_payable": fig.total_payable_euros,
        }

    def load_period_journal_movements(
        self, year: int, *, exclude_source_prefixes: Optional[Sequence[str]] = None
    ) -> List[dict]:
        """Sum journal_lines for the period by account_code."""
        try:
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.period import default_period_for_year

        period = default_period_for_year(year)
        prow = self.conn.execute(
            "SELECT id FROM accounting_periods WHERE label = ?",
            (period.label,),
        ).fetchone()
        if not prow:
            return []
        sql = """
            SELECT
                jl.account_code AS account_code,
                COALESCE(la.account_name, '') AS account_name,
                SUM(jl.debit_cents) AS debit_cents,
                SUM(jl.credit_cents) AS credit_cents
            FROM journal_lines jl
            JOIN journal_entries je ON je.id = jl.journal_entry_id
            LEFT JOIN ledger_accounts la ON la.account_code = jl.account_code
            WHERE je.period_id = ?
        """
        params: List[Any] = [int(prow["id"])]
        for prefix in exclude_source_prefixes or ():
            sql += " AND je.source_transaction_uuid NOT LIKE ?"
            params.append(f"{prefix}%")
        sql += " GROUP BY jl.account_code ORDER BY jl.account_code"
        rows = self.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def build_draft_trial_balance(
        self, year: int, *, exclude_source_prefixes: Optional[Sequence[str]] = None
    ):
        """Openings + period journals → draft TrialBalance."""
        try:
            from .accounts.trial_balance import build_trial_balance_from_maps
        except (ImportError, ModuleNotFoundError):
            from accounts.trial_balance import build_trial_balance_from_maps

        openings = self.load_opening_balances(year)
        movements = self.load_period_journal_movements(
            year, exclude_source_prefixes=exclude_source_prefixes
        )
        return build_trial_balance_from_maps(
            year, openings=openings, movements=movements
        )

    def load_ledger_account_types(self) -> Dict[str, str]:
        """Map account_code → account_type from ledger_accounts."""
        rows = self.conn.execute(
            """
            SELECT account_code, account_type
            FROM ledger_accounts
            WHERE account_code IS NOT NULL AND account_code != ''
            """
        ).fetchall()
        return {
            str(r["account_code"]): str(r["account_type"] or "").upper()
            for r in rows
        }

    def build_draft_financial_statements(self, year: int):
        """
        Draft P&L + BS from Draft_TB + ledger account types.

        P&L uses TB **excluding** ``ye-close:`` journals (so income/expense still
        show after year-end close). Balance sheet uses the full post-close TB.
        """
        try:
            from .accounts.closing_journals import YE_CLOSE_SOURCE_PREFIX
            from .accounts.financial_statements import (
                build_balance_sheet,
                build_profit_and_loss,
                FinancialStatements,
            )
        except (ImportError, ModuleNotFoundError):
            from accounts.closing_journals import YE_CLOSE_SOURCE_PREFIX
            from accounts.financial_statements import (
                build_balance_sheet,
                build_profit_and_loss,
                FinancialStatements,
            )

        types = self.load_ledger_account_types()
        tb_pre = self.build_draft_trial_balance(
            year, exclude_source_prefixes=(YE_CLOSE_SOURCE_PREFIX,)
        )
        tb_post = self.build_draft_trial_balance(year)
        pnl = build_profit_and_loss(tb_pre, types)
        bs = build_balance_sheet(
            tb_post,
            farm_net_euros=pnl.farm_net_euros,
            account_types=types,
            capital_bridge_tb=tb_pre,
        )
        return FinancialStatements(
            year=year, profit_and_loss=pnl, balance_sheet=bs
        )

    def load_provisional_amount(
        self, year: int, input_kind: str, reference: Optional[str] = None
    ) -> Optional[dict]:
        """
        Return one provisional_inputs row, or None.

        Prefers ``reference`` match across all periods (tax C/F into ``year`` may
        sit on an older period_id from when the import first ran). Falls back to
        the accounting period for ``year``.
        """
        try:
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.period import default_period_for_year

        exists = self.conn.execute(
            """
            SELECT 1 FROM sqlite_master
            WHERE type='table' AND name='provisional_inputs'
            """
        ).fetchone()
        if not exists:
            return None

        row = None
        if reference:
            row = self.conn.execute(
                """
                SELECT amount_cents, reference, notes, source_document
                FROM provisional_inputs
                WHERE input_kind = ? AND reference = ?
                ORDER BY id DESC LIMIT 1
                """,
                (input_kind, reference),
            ).fetchone()

        if row is None:
            period = default_period_for_year(year)
            prow = self.conn.execute(
                "SELECT id FROM accounting_periods WHERE label = ?",
                (period.label,),
            ).fetchone()
            if prow:
                if reference:
                    row = self.conn.execute(
                        """
                        SELECT amount_cents, reference, notes, source_document
                        FROM provisional_inputs
                        WHERE period_id = ? AND input_kind = ? AND reference = ?
                        ORDER BY id DESC LIMIT 1
                        """,
                        (int(prow["id"]), input_kind, reference),
                    ).fetchone()
                else:
                    row = self.conn.execute(
                        """
                        SELECT amount_cents, reference, notes, source_document
                        FROM provisional_inputs
                        WHERE period_id = ? AND input_kind = ?
                        ORDER BY id DESC LIMIT 1
                        """,
                        (int(prow["id"]), input_kind),
                    ).fetchone()

        if row is None and reference is None:
            # Last resort: any row of this kind (newest)
            row = self.conn.execute(
                """
                SELECT amount_cents, reference, notes, source_document
                FROM provisional_inputs
                WHERE input_kind = ?
                ORDER BY id DESC LIMIT 1
                """,
                (input_kind,),
            ).fetchone()

        if not row or row["amount_cents"] is None:
            return None
        cents = int(row["amount_cents"])
        return {
            "amount_cents": cents,
            "amount_euros": round(cents / 100.0, 2),
            "reference": row["reference"] or "",
            "notes": row["notes"] or "",
            "source_document": row["source_document"] or "",
        }

    def build_losses_cf_note_rows(self, year: int) -> List[dict]:
        """Working Losses_CF tab rows: tax C/F + draft farm P&L."""
        try:
            from .accounts.financial_statements import (
                EMPLOYMENT_CODE,
                build_losses_cf_note,
            )
        except (ImportError, ModuleNotFoundError):
            from accounts.financial_statements import (
                EMPLOYMENT_CODE,
                build_losses_cf_note,
            )

        fs = self.build_draft_financial_statements(year)
        tax = self.load_provisional_amount(
            year, "TAX_LOSS_CF", reference=f"farming_losses_cf_to_{year}"
        )
        if tax is None:
            tax = self.load_provisional_amount(year, "TAX_LOSS_CF")
        ca = self.load_provisional_amount(
            year, "CA_CF", reference=f"capital_allowances_cf_to_{year}"
        )
        if ca is None:
            ca = self.load_provisional_amount(year, "CA_CF")
        tb = self.build_draft_trial_balance(year)
        emp_euros = None
        for ln in tb.lines:
            if ln.account_code == EMPLOYMENT_CODE:
                # credit balance → positive income
                emp_euros = round(
                    (ln.closing_credit_cents - ln.closing_debit_cents) / 100.0, 2
                )
                break
        src = ""
        if tax:
            bits = [tax.get("source_document") or "", tax.get("notes") or ""]
            src = " — ".join(b for b in bits if b)
        return build_losses_cf_note(
            year,
            farm_net_euros=fs.profit_and_loss.farm_net_euros,
            tax_loss_cf_euros=tax["amount_euros"] if tax else None,
            ca_cf_euros=ca["amount_euros"] if ca else None,
            employment_euros=emp_euros,
            tax_loss_source=src,
        )

    def post_ye_closing_journals(
        self, year: int, *, include_drawings: bool = True
    ) -> dict:
        """
        Replace YE closing journals (P&L → capital, optionally drawings → capital).

        Sources ``ye-close:{year}:…``. Rebuilds from TB after deleting prior closes
        so re-runs are idempotent.
        """
        try:
            from .accounts.closing_journals import (
                YE_CLOSE_SOURCE_PREFIX,
                build_closing_entries,
            )
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.closing_journals import (
                YE_CLOSE_SOURCE_PREFIX,
                build_closing_entries,
            )
            from accounts.period import default_period_for_year

        period_id = self.ensure_accounting_period(year)
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute(
                """
                DELETE FROM journal_lines WHERE journal_entry_id IN (
                    SELECT id FROM journal_entries
                    WHERE period_id = ?
                      AND source_transaction_uuid LIKE ?
                )
                """,
                (period_id, f"{YE_CLOSE_SOURCE_PREFIX}%"),
            )
            cur.execute(
                """
                DELETE FROM journal_entries
                WHERE period_id = ?
                  AND source_transaction_uuid LIKE ?
                """,
                (period_id, f"{YE_CLOSE_SOURCE_PREFIX}%"),
            )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        # TB now excludes prior closing journals
        tb = self.build_draft_trial_balance(year)
        types = self.load_ledger_account_types()
        entries = build_closing_entries(
            year,
            tb,
            types,
            include_drawings=include_drawings,
            period=default_period_for_year(year),
        )

        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            now = _utcnow()
            for entry in entries:
                cur.execute(
                    """
                    INSERT INTO journal_entries (
                        entry_uuid, period_id, entry_date, narration,
                        source_transaction_uuid, status, review_required,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.entry_uuid,
                        period_id,
                        entry.entry_date,
                        entry.narration,
                        entry.source_transaction_uuid,
                        entry.status,
                        1 if entry.review_required else 0,
                        now,
                        now,
                    ),
                )
                entry_id = int(cur.lastrowid)
                for i, line in enumerate(entry.lines, start=1):
                    cur.execute(
                        """
                        INSERT INTO journal_lines (
                            journal_entry_id, line_no, account_code,
                            debit_cents, credit_cents, memo
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry_id,
                            i,
                            line.account_code,
                            int(line.debit_cents or 0),
                            int(line.credit_cents or 0),
                            line.memo or None,
                        ),
                    )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        tb_after = self.build_draft_trial_balance(year)
        try:
            from .accounts.closing_journals import accounts_to_close
        except (ImportError, ModuleNotFoundError):
            from accounts.closing_journals import accounts_to_close

        leftovers = accounts_to_close(
            tb_after, types, include_drawings=include_drawings
        )
        return {
            "period_id": period_id,
            "posted": len(entries),
            "include_drawings": include_drawings,
            "pnl_cleared": len(leftovers) == 0,
            "leftover_accounts": [ln.account_code for ln, _, _ in leftovers],
        }

    def roll_forward_openings(
        self, from_year: int, to_year: int, *, require_pnl_cleared: bool = True
    ) -> dict:
        """
        Replace ``opening_balances`` for ``to_year`` from closing BS of ``from_year``.

        Requires P&L/drawings cleared (post ``--post-closing-journals`` first)
        unless ``require_pnl_cleared=False``.
        """
        try:
            from .accounts.closing_journals import closing_bs_opening_lines
            from .accounts.openings import totals
        except (ImportError, ModuleNotFoundError):
            from accounts.closing_journals import closing_bs_opening_lines
            from accounts.openings import totals

        if to_year != from_year + 1:
            raise ValueError(
                f"roll-forward expects consecutive years "
                f"(from={from_year} to={to_year})"
            )

        tb = self.build_draft_trial_balance(from_year)
        types = self.load_ledger_account_types()
        lines = closing_bs_opening_lines(
            tb,
            types,
            from_year=from_year,
            require_pnl_cleared=require_pnl_cleared,
        )
        if not lines:
            raise ValueError(
                f"no BS closing balances to roll from {from_year} "
                "(empty trial balance?)"
            )
        stats = self.replace_opening_balances(to_year, lines)
        debits, credits = totals(lines)
        return {
            **stats,
            "from_year": from_year,
            "to_year": to_year,
            "debit_euros": round(debits / 100.0, 2),
            "credit_euros": round(credits / 100.0, 2),
        }

    def count_journals(self, year: int) -> int:
        period = self.conn.execute(
            "SELECT id FROM accounting_periods WHERE tax_year = ?",
            (year,),
        ).fetchone()
        if not period:
            return 0
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM journal_entries WHERE period_id = ?",
            (period["id"],),
        ).fetchone()
        return int(row["n"]) if row else 0

    def load_journal_export_rows(self, year: int) -> List[dict]:
        """
        Flatten journal entries + lines for ODS export (cash book → TB bridge).

        One row per journal line; entry fields repeated. Amounts in euros.
        """
        try:
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.period import default_period_for_year

        period = default_period_for_year(year)
        prow = self.conn.execute(
            "SELECT id FROM accounting_periods WHERE label = ?",
            (period.label,),
        ).fetchone()
        if not prow:
            return []
        rows = self.conn.execute(
            """
            SELECT
                je.entry_date AS entry_date,
                je.source_transaction_uuid AS source_uuid,
                je.narration AS narration,
                je.status AS status,
                je.review_required AS review_required,
                jl.line_no AS line_no,
                jl.account_code AS account_code,
                COALESCE(la.account_name, '') AS account_name,
                jl.debit_cents AS debit_cents,
                jl.credit_cents AS credit_cents,
                COALESCE(jl.memo, '') AS memo
            FROM journal_entries je
            JOIN journal_lines jl ON jl.journal_entry_id = je.id
            LEFT JOIN ledger_accounts la ON la.account_code = jl.account_code
            WHERE je.period_id = ?
            ORDER BY je.entry_date, je.id, jl.line_no
            """,
            (int(prow["id"]),),
        ).fetchall()
        out: List[dict] = []
        for r in rows:
            src = (r["source_uuid"] or "").strip()
            if src.startswith("ye-"):
                kind = src.split(":", 1)[0]  # ye-stock / ye-fa / ye-bs / ye-cgt / ye-close
            else:
                kind = "cash"
            out.append(
                {
                    "entry_date": r["entry_date"] or "",
                    "kind": kind,
                    "source_uuid": src,
                    "narration": r["narration"] or "",
                    "status": r["status"] or "",
                    "review_required": "Y" if r["review_required"] else "",
                    "line_no": int(r["line_no"] or 0),
                    "account_code": r["account_code"] or "",
                    "account_name": r["account_name"] or "",
                    "debit": cents_to_euros(int(r["debit_cents"] or 0)),
                    "credit": cents_to_euros(int(r["credit_cents"] or 0)),
                    "memo": r["memo"] or "",
                }
            )
        return out

    def lock_year(self, year: int) -> dict:
        """
        Set ``review_status = LOCKED`` for all transactions in ``year``.

        Clears ``review_required``. Returns counts before/after.
        """
        before = self.conn.execute(
            """
            SELECT review_status, COUNT(*) AS n
            FROM transactions WHERE year = ?
            GROUP BY review_status
            """,
            (year,),
        ).fetchall()
        total = self.count_year(year)
        if total == 0:
            return {"year": year, "updated": 0, "total": 0, "before": {}}

        cur = self.conn.execute(
            """
            UPDATE transactions
            SET review_status = 'LOCKED',
                review_required = 0,
                updated_at = ?
            WHERE year = ?
            """,
            (_utcnow(), year),
        )
        self.conn.commit()
        return {
            "year": year,
            "updated": int(cur.rowcount),
            "total": total,
            "before": {str(r["review_status"]): int(r["n"]) for r in before},
        }

    def unlock_year(self, year: int) -> dict:
        """
        Set ``review_status = REVIEWED`` for previously LOCKED rows in ``year``.

        Leaves non-LOCKED rows unchanged. Returns counts before/after.
        """
        before = self.conn.execute(
            """
            SELECT review_status, COUNT(*) AS n
            FROM transactions WHERE year = ?
            GROUP BY review_status
            """,
            (year,),
        ).fetchall()
        total = self.count_year(year)
        locked = self.conn.execute(
            "SELECT COUNT(*) AS n FROM transactions WHERE year = ? AND review_status = 'LOCKED'",
            (year,),
        ).fetchone()
        locked_n = int(locked["n"]) if locked else 0
        if total == 0 or locked_n == 0:
            return {
                "year": year,
                "updated": 0,
                "total": total,
                "before": {str(r["review_status"]): int(r["n"]) for r in before},
            }

        cur = self.conn.execute(
            """
            UPDATE transactions
            SET review_status = 'REVIEWED',
                updated_at = ?
            WHERE year = ? AND review_status = 'LOCKED'
            """,
            (_utcnow(), year),
        )
        self.conn.commit()
        return {
            "year": year,
            "updated": int(cur.rowcount),
            "total": total,
            "before": {str(r["review_status"]): int(r["n"]) for r in before},
        }

    def ensure_ledger_account(
        self,
        code: str,
        name: str,
        account_type: str,
        normal_balance: str,
    ) -> None:
        """Insert ledger account if missing (does not overwrite existing)."""
        self.conn.execute(
            """
            INSERT OR IGNORE INTO ledger_accounts
                (account_code, account_name, account_type, normal_balance)
            VALUES (?, ?, ?, ?)
            """,
            (code, name, account_type, normal_balance),
        )
        self.conn.commit()

    def replace_opening_balances(
        self,
        year: int,
        lines: List,
    ) -> dict:
        """
        Replace all opening_balances for the period ``year``.

        ``lines`` are objects with account_code, debit_cents, credit_cents, notes
        (e.g. accounts.openings.OpeningBalanceLine).
        """
        period_id = self.ensure_accounting_period(year)
        try:
            from .accounts.openings import OPENING_LEDGER_EXTRAS
        except (ImportError, ModuleNotFoundError):
            from accounts.openings import OPENING_LEDGER_EXTRAS
        for code, name, atype, bal in OPENING_LEDGER_EXTRAS:
            self.ensure_ledger_account(code, name, atype, bal)

        cur = self.conn.cursor()
        cur.execute("BEGIN;")
        try:
            cur.execute(
                "DELETE FROM opening_balances WHERE period_id = ?",
                (period_id,),
            )
            for ln in lines:
                cur.execute(
                    """
                    INSERT INTO opening_balances (
                        period_id, account_code, debit_cents, credit_cents, notes
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        period_id,
                        ln.account_code,
                        int(ln.debit_cents or 0),
                        int(ln.credit_cents or 0),
                        ln.notes or None,
                    ),
                )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        debits = sum(int(ln.debit_cents or 0) for ln in lines)
        credits = sum(int(ln.credit_cents or 0) for ln in lines)
        return {
            "period_id": period_id,
            "year": year,
            "rows": len(lines),
            "debit_cents": debits,
            "credit_cents": credits,
            "balanced": debits == credits,
        }

    def load_opening_balances(self, year: int) -> List[dict]:
        """
        Return opening_balances for ``year`` joined to ledger names.

        Each row: account_code, account_name, debit_cents, credit_cents, notes.
        Empty list if the period or openings are missing.
        """
        try:
            from .accounts.period import default_period_for_year
        except (ImportError, ModuleNotFoundError):
            from accounts.period import default_period_for_year

        period = default_period_for_year(year)
        cur = self.conn.cursor()
        prow = cur.execute(
            "SELECT id FROM accounting_periods WHERE label = ?",
            (period.label,),
        ).fetchone()
        if not prow:
            return []
        period_id = int(prow["id"])
        rows = cur.execute(
            """
            SELECT
                o.account_code AS account_code,
                COALESCE(la.account_name, '') AS account_name,
                o.debit_cents AS debit_cents,
                o.credit_cents AS credit_cents,
                COALESCE(o.notes, '') AS notes
            FROM opening_balances o
            LEFT JOIN ledger_accounts la
                ON la.account_code = o.account_code
            WHERE o.period_id = ?
            ORDER BY o.account_code
            """,
            (period_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self.conn.close()
        self._log("Connection closed.")

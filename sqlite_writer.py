#!/usr/bin/env python3
"""
sqlite_writer.py
----------------
Optional archival writer: takes all Transaction objects for a given year
from TransactionManager and writes them into a SQLite database.

- Does NOT affect spreadsheet generation.
- Only used when a CLI flag (e.g. --store-to-db) is set.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, List

from bookkeeping.transaction import Transaction
from bookkeeping.transaction_manager import TransactionManager  # adjust import if needed


class SQLiteWriter:
    def __init__(self, db_path: Path, debug: bool = False) -> None:
        self.db_path = Path(db_path)
        self.debug = debug
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._log(f"Connected to SQLite DB at {self.db_path}")
        self._create_schema()

    # ----------------------------------------------------------
    def _log(self, msg: str) -> None:
        if self.debug:
            print(f"[SQLiteWriter] {msg}")

    # ----------------------------------------------------------
    def _create_schema(self) -> None:
        """
        Create a minimal 'transactions' table if it does not exist.
        You can extend this schema later if you want more fields.
        """
        self._log("Ensuring 'transactions' table exists...")
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                year INTEGER,
                month TEXT,
                day INTEGER,
                description TEXT,
                normalizedDesc TEXT,
                mapped_to_column TEXT,
                value REAL,
                type TEXT,
                raw_description TEXT,
                ingestion_timestamp TEXT NOT NULL
            );
            """
        )
        self.conn.commit()
        self._log("Schema ready.")

    # ----------------------------------------------------------
    def _txn_to_params(self, txn: Transaction) -> tuple:
        """
        Convert a Transaction into a parameter tuple matching the INSERT order.
        """
        date_str = txn.date_str  # formatted date
        year = txn.get_year()
        month = txn.get_month()
        day = txn.get_day()
        description = txn.get_description()
        normalized = txn.get_normalized_desc()
        mapped_col = txn.get_mapped_column()
        value = txn.get_value()
        ttype = txn.get_type()
        raw_desc = txn.get_raw_description()
        ts = datetime.utcnow().isoformat(timespec="seconds")

        return (
            date_str,
            year,
            month,
            day,
            description,
            normalized,
            mapped_col,
            value,
            ttype,
            raw_desc,
            ts,
        )

    # ----------------------------------------------------------
    def write_year(self, tm: TransactionManager, year: int) -> int:
        """
        Connects to the DB, fetches all transactions for the given year
        from the TransactionManager, and writes each one to the DB.

        Returns the number of rows inserted.
        """
        transactions: List[Transaction] = tm.get_transactions_for_year(year)
        self._log(f"Archiving {len(transactions)} transactions for year {year}")

        if not transactions:
            self._log("No transactions to archive.")
            return 0

        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")  # one transaction for speed & integrity
            for txn in transactions:
                params = self._txn_to_params(txn)
                cur.execute(
                    """
                    INSERT INTO transactions (
                        date,
                        year,
                        month,
                        day,
                        description,
                        normalizedDesc,
                        mapped_to_column,
                        value,
                        type,
                        raw_description,
                        ingestion_timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    params,
                )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

        self._log(f"Archived {len(transactions)} transactions to {self.db_path}")
        return len(transactions)

    # ----------------------------------------------------------
    def close(self) -> None:
        self.conn.close()
        self._log("Connection closed.")

#!/usr/bin/env python3
"""
main.py
-------
Farm Accounts / Bookkeeping automation.

Default path (SQLite cutover):
  PDF → parse → sync rule CSVs → SQLite transactions → ODSWriter

Regen reports without re-parsing:
  --regen-from-db

Escape hatch (ODS from in-memory parse, optional DB archive):
  --ods-from-memory [--store-to-db]

Rules only:
  --sync-rules

Accounts pack from SQLite (Opening TB + milestones):
  --export-accounts

YE stock movement journals (farming + HIT):
  --post-stock-journals

YE FA depreciation journals (provisional rates):
  --post-fa-journals

YE BS leads (debtors / creditors / loans):
  --post-bs-leads-journals

Share / Pershing CGT (Mercer base cost + bank proceeds):
  --post-share-cgt-journals

YE closing (P&L + drawings → capital) and roll-forward openings:
  --post-closing-journals
  --roll-forward-openings [--to-year YYYY]
"""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .parser import Parser
    from .ods_writer import ODSWriter
    from .transaction_manager import TransactionManager
    from .sqlite_writer import SQLiteWriter
    from .csv_db_sync import RulesCsvSync, collateral_dir_from_parser_maps
    from .review_report import print_classification_summary, write_review_csv
    from .accounts.accounts_ods import write_accounts_workbook
    from .accounts.stock_journals import YE_2024_STOCK, stock_movement_summary
    from .accounts.fa_journals import (
        YE_2024_FA_BASE,
        fa_register_rows,
        with_additions,
    )
    from .accounts.bs_leads_journals import (
        YE_2024_BS_LEADS,
        bs_leads_summary_rows,
    )
    from .accounts.openings import (
        ACCRUALS_CODE,
        DEBTORS_CODE,
        LOAN_CU_CODE,
        LOAN_MORTGAGE_CODE,
        LOAN_TERM_CODE,
    )
except (ImportError, ModuleNotFoundError):
    from parser import Parser
    from ods_writer import ODSWriter
    from transaction_manager import TransactionManager
    from sqlite_writer import SQLiteWriter
    from csv_db_sync import RulesCsvSync, collateral_dir_from_parser_maps
    from review_report import print_classification_summary, write_review_csv
    from accounts.accounts_ods import write_accounts_workbook
    from accounts.stock_journals import YE_2024_STOCK, stock_movement_summary
    from accounts.fa_journals import (
        YE_2024_FA_BASE,
        fa_register_rows,
        with_additions,
    )
    from accounts.bs_leads_journals import (
        YE_2024_BS_LEADS,
        bs_leads_summary_rows,
    )
    from accounts.openings import (
        ACCRUALS_CODE,
        DEBTORS_CODE,
        LOAN_CU_CODE,
        LOAN_MORTGAGE_CODE,
        LOAN_TERM_CODE,
    )


def _require_db_path(parser: Parser) -> Path:
    db_path = parser.get_db_path()
    if not db_path:
        raise RuntimeError(
            "database_path must be set in bookkeepingColumns.yaml "
            "(SQLite is the ODS source of truth)."
        )
    return Path(db_path)


def _collateral_dir(parser: Parser) -> Path | None:
    return collateral_dir_from_parser_maps(parser.map_raw_to_meaning)


def _sync_rules(store: SQLiteWriter, parser: Parser, debug: bool = False) -> None:
    collateral = _collateral_dir(parser)
    if collateral is None:
        print("⚠️  No collateral dir (map_raw_to_meaning unset); skipping rules sync")
        return
    desc = collateral / "description_rules.csv"
    clas = collateral / "classification_rules.csv"
    if not desc.exists() or not clas.exists():
        print(f"⚠️  Sprint 1 CSVs missing in {collateral}; skipping rules sync")
        return
    stats = RulesCsvSync(store, collateral, debug=debug).sync()
    print(f"📒 Rules synced from {collateral} ({stats.summary()})")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Farm Accounts PDF → SQLite → ODS automation."
    )
    ap.add_argument(
        "--config", required=True, type=Path, help="Path to bookkeepingColumns.yaml"
    )
    ap.add_argument("--year", required=True, type=int, help="Target accounting year")
    ap.add_argument("--debug", action="store_true", help="Enable verbose debug output")
    ap.add_argument(
        "--regen-from-db",
        action="store_true",
        help="Skip PDF parse; write ODS from existing SQLite data for --year",
    )
    ap.add_argument(
        "--ods-from-memory",
        action="store_true",
        help="Legacy: write ODS from parsed TransactionManager (not from SQLite)",
    )
    ap.add_argument(
        "--store-to-db",
        action="store_true",
        help="With --ods-from-memory, also archive parsed transactions to SQLite",
    )
    ap.add_argument(
        "--sync-rules",
        action="store_true",
        help="Sync year rule CSVs into SQLite then exit (no PDF/ODS)",
    )
    ap.add_argument(
        "--post-journals",
        action="store_true",
        help="Post draft cash journals from SQLite bank txns for --year then exit",
    )
    ap.add_argument(
        "--lock-year",
        action="store_true",
        help="Set review_status=LOCKED for all SQLite txns in --year then exit",
    )
    ap.add_argument(
        "--unlock-year",
        action="store_true",
        help="Set LOCKED txns in --year back to REVIEWED then exit",
    )
    ap.add_argument(
        "--locked-only",
        action="store_true",
        help="With --post-journals, only post LOCKED transactions",
    )
    ap.add_argument(
        "--skip-rules-sync",
        action="store_true",
        help="Do not sync CSVs into SQLite on the default path",
    )
    ap.add_argument(
        "--review-report",
        action="store_true",
        help="Write review_items_<year>.csv to the output dir",
    )
    ap.add_argument(
        "--export-accounts",
        action="store_true",
        help=(
            "Write Accounts_<year>.ods from SQLite (Milestones + Opening_TB "
            "+ Stock_YE + FA_register + BS_leads + Draft_TB + "
            "Profit_and_Loss + Balance_Sheet) then exit"
        ),
    )
    ap.add_argument(
        "--post-stock-journals",
        action="store_true",
        help=(
            "Post DRAFT YE stock movement journals (farming + HIT) for --year "
            "then exit (does not replace cash journals)"
        ),
    )
    ap.add_argument(
        "--post-fa-journals",
        action="store_true",
        help=(
            "Post DRAFT YE FA depreciation journals for --year "
            "(provisional YE 2023 rates; additions already in cash journals)"
        ),
    )
    ap.add_argument(
        "--post-bs-leads-journals",
        action="store_true",
        help=(
            "Post DRAFT YE BS leads journals for --year "
            "(debtors / accruals / business loans)"
        ),
    )
    ap.add_argument(
        "--post-share-cgt-journals",
        action="store_true",
        help=(
            "Post DRAFT share/Pershing CGT journals for --year "
            "(reclass 1400→3000 proceeds; raise 2300 CGT vs drawings)"
        ),
    )
    ap.add_argument(
        "--post-closing-journals",
        action="store_true",
        help=(
            "Post DRAFT YE closing journals for --year "
            "(clear P&L + drawings into capital 3000)"
        ),
    )
    ap.add_argument(
        "--roll-forward-openings",
        action="store_true",
        help=(
            "Replace opening_balances for --to-year from closing BS of --year "
            "(run --post-closing-journals on --year first)"
        ),
    )
    ap.add_argument(
        "--to-year",
        type=int,
        default=None,
        help="Target year for --roll-forward-openings (default: --year + 1)",
    )
    args = ap.parse_args()

    if args.regen_from_db and args.ods_from_memory:
        raise SystemExit("Use only one of --regen-from-db or --ods-from-memory.")

    parser = Parser(config_path=args.config, debug=args.debug)
    output_path = parser.get_output_path()
    writer = ODSWriter(output_dir=output_path, debug=args.debug)

    if args.roll_forward_openings:
        to_year = args.to_year if args.to_year is not None else args.year + 1
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            stats = store.roll_forward_openings(args.year, to_year)
            bal = "balanced" if stats["balanced"] else "OUT OF BALANCE"
            print(
                f"➡️  Roll-forward openings {args.year} → {to_year}: "
                f"rows={stats['rows']} "
                f"DR={stats['debit_euros']:,.2f} CR={stats['credit_euros']:,.2f} "
                f"{bal}"
            )
        except ValueError as exc:
            raise SystemExit(f"--roll-forward-openings failed: {exc}") from exc
        finally:
            store.close()
        return

    if args.post_share_cgt_journals:
        if args.year != 2024:
            raise SystemExit(
                "--post-share-cgt-journals currently supports --year 2024 only "
                "(locked Mercer/Pershing figures in accounts.share_cgt_journals)."
            )
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            stats = store.post_share_cgt_journals(args.year)
            print(
                f"📈 Share CGT journals for {args.year}: posted={stats['posted']} "
                f"proceeds={stats['proceeds']:,.2f} "
                f"base_cost={stats['base_cost']:,.2f} "
                f"gain={stats['gain']:,.2f} "
                f"cgt={stats['cgt']:,.2f} "
                f"surcharge={stats['surcharge']:,.2f} "
                f"total={stats['total_payable']:,.2f} (DRAFT; review_required)"
            )
        finally:
            store.close()
        return

    if args.post_closing_journals:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            stats = store.post_ye_closing_journals(args.year)
            print(
                f"📕 YE closing journals for {args.year}: posted={stats['posted']} "
                f"pnl_cleared={stats['pnl_cleared']} "
                f"include_drawings={stats['include_drawings']} "
                f"(DRAFT; review_required)"
            )
            if stats["leftover_accounts"]:
                print(
                    f"   leftover (not cleared): {', '.join(stats['leftover_accounts'])}"
                )
        finally:
            store.close()
        return

    if args.post_bs_leads_journals:
        if args.year != 2024:
            raise SystemExit(
                "--post-bs-leads-journals currently supports --year 2024 only."
            )
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            stats = store.post_ye_bs_leads_journals(args.year)
            print(
                f"📋 YE BS leads journals for {args.year}: posted={stats['posted']} "
                f"debtors_close={stats['debtors_close']:,.2f} "
                f"accruals_close={stats['accruals_close']:,.2f} "
                f"loans_cleared={stats['loans_cleared']} (DRAFT; review_required)"
            )
        finally:
            store.close()
        return

    if args.post_fa_journals:
        if args.year != 2024:
            raise SystemExit(
                "--post-fa-journals currently supports --year 2024 only "
                "(YE_2024_FA_BASE provisional rates)."
            )
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            base = YE_2024_FA_BASE
            stats = store.post_ye_fa_journals(
                args.year,
                equipment_dep=base.equipment.dep_charge,
                motor_dep=base.motor.dep_charge,
                buildings_dep=base.buildings.dep_charge,
            )
            print(
                f"🏗️  YE FA dep journals for {args.year}: posted={stats['posted']} "
                f"equip_add={stats['equipment_additions']:,.2f} "
                f"motor_add={stats['motor_additions']:,.2f} "
                f"dep equip={stats['equipment_dep']:,.2f} "
                f"motor={stats['motor_dep']:,.2f} "
                f"buildings={stats['buildings_dep']:,.2f} "
                f"(DRAFT; review_required)"
            )
        finally:
            store.close()
        return

    if args.post_stock_journals:
        if args.year != 2024:
            raise SystemExit(
                "--post-stock-journals currently supports --year 2024 only "
                "(locked figures in accounts.stock_journals.YE_2024_STOCK)."
            )
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            fig = YE_2024_STOCK
            stats = store.post_ye_stock_journals(
                args.year,
                farming_open=fig.farming_open,
                farming_close=fig.farming_close,
                hit_open=fig.hit_open,
                hit_close=fig.hit_close,
            )
            print(
                f"🐴 YE stock journals for {args.year}: posted={stats['posted']} "
                f"farming_mv={stats['farming_movement_euros']:,.2f} "
                f"hit_mv={stats['hit_movement_euros']:,.2f} (DRAFT)"
            )
        finally:
            store.close()
        return

    if args.export_accounts:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            lines = store.load_opening_balances(args.year)
            if not lines:
                print(
                    f"⚠️  No opening_balances for {args.year} in {db_path}. "
                    "Import YE TB first (e.g. import_opening_balances_2024.py)."
                )
                return
            out_dir = Path(output_path) if output_path else Path("./output")
            out_file = out_dir / f"Accounts_{args.year}.ods"
            stock_rows = None
            fa_rows = None
            bs_rows = None
            if args.year == 2024:
                stock_rows = stock_movement_summary(YE_2024_STOCK)
                adds = store.capital_purchase_additions_by_ledger(args.year)
                fa_rows = fa_register_rows(
                    with_additions(
                        YE_2024_FA_BASE,
                        equipment_additions=adds.get("1500", 0.0),
                        motor_additions=adds.get("1510", 0.0),
                        buildings_additions=adds.get("1530", 0.0),
                        land_additions=adds.get("1520", 0.0),
                    )
                )

                def _liab(code: str) -> float:
                    return abs(store.opening_balance_euros(args.year, code))

                bs_rows = bs_leads_summary_rows(
                    debtors_open=max(
                        0.0, store.opening_balance_euros(args.year, DEBTORS_CODE)
                    ),
                    accruals_open=_liab(ACCRUALS_CODE),
                    term_loan_open=_liab(LOAN_TERM_CODE),
                    mortgage_open=_liab(LOAN_MORTGAGE_CODE),
                    cu_loan_open=_liab(LOAN_CU_CODE),
                    figures=YE_2024_BS_LEADS,
                )
            draft_tb = store.build_draft_trial_balance(args.year)
            draft_tb_rows = draft_tb.to_rows()
            draft_tb_meta = {
                "opening_debit": round(draft_tb.total_opening_debits() / 100.0, 2),
                "opening_credit": round(draft_tb.total_opening_credits() / 100.0, 2),
                "period_debit": round(draft_tb.total_period_debits() / 100.0, 2),
                "period_credit": round(draft_tb.total_period_credits() / 100.0, 2),
                "closing_debit": round(draft_tb.total_closing_debits() / 100.0, 2),
                "closing_credit": round(draft_tb.total_closing_credits() / 100.0, 2),
                "closing_balanced": draft_tb.closing_balanced(),
            }
            # Journals tab: keep for 2024 accountant review only (not needed from 2025+)
            journal_rows = (
                store.load_journal_export_rows(args.year)
                if args.year == 2024
                else None
            )
            fs = store.build_draft_financial_statements(args.year)
            losses_cf_rows = store.build_losses_cf_note_rows(args.year)
            write_accounts_workbook(
                year=args.year,
                opening_lines=lines,
                output_path=out_file,
                stock_rows=stock_rows,
                fa_rows=fa_rows,
                bs_rows=bs_rows,
                journal_rows=journal_rows,
                draft_tb_rows=draft_tb_rows,
                draft_tb_meta=draft_tb_meta,
                pnl_rows=fs.profit_and_loss.to_rows(),
                balance_sheet_rows=fs.balance_sheet.to_rows(),
                losses_cf_rows=losses_cf_rows,
            )
            debits = sum(int(r["debit_cents"] or 0) for r in lines)
            credits = sum(int(r["credit_cents"] or 0) for r in lines)
            bal = "balanced" if debits == credits else "OUT OF BALANCE"
            tb_bal = (
                "balanced" if draft_tb.closing_balanced() else "OUT OF BALANCE"
            )
            bs_bal = (
                "balanced"
                if fs.balance_sheet.balanced
                else "OUT OF BALANCE"
            )
            loss_total = next(
                (
                    r.get("amount")
                    for r in losses_cf_rows
                    if r.get("section") == "total" and r.get("amount") != ""
                ),
                None,
            )
            loss_bit = (
                f"; indicative losses={loss_total:,.2f}"
                if isinstance(loss_total, (int, float))
                else ""
            )
            j_bit = (
                f"Journals lines={len(journal_rows)}; "
                if journal_rows is not None
                else ""
            )
            print(
                f"📒 Accounts pack → {out_file} "
                f"(Opening_TB lines={len(lines)} "
                f"DR={debits/100:.2f} CR={credits/100:.2f} {bal}; "
                f"{j_bit}"
                f"Draft_TB lines={len(draft_tb.lines)} "
                f"close DR={draft_tb_meta['closing_debit']:,.2f} "
                f"CR={draft_tb_meta['closing_credit']:,.2f} {tb_bal}; "
                f"farm P&L={fs.profit_and_loss.farm_net_euros:,.2f}; "
                f"BS net assets={fs.balance_sheet.net_assets_euros:,.2f} "
                f"financed-by {bs_bal}{loss_bit})"
            )
        finally:
            store.close()
        return

    if args.sync_rules:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            _sync_rules(store, parser, debug=args.debug)
        finally:
            store.close()
        return

    if args.lock_year and args.unlock_year:
        raise SystemExit("Use only one of --lock-year or --unlock-year.")

    if args.lock_year:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            stats = store.lock_year(args.year)
            if stats["total"] == 0:
                print(f"⚠️  No transactions in SQLite for {args.year} ({db_path}).")
                return
            print(
                f"🔒 Locked year {args.year}: updated={stats['updated']} "
                f"total={stats['total']} was={stats['before']}"
            )
            print(
                "   Note: a full PDF re-parse overwrites LOCKED; "
                "use --regen-from-db to refresh ODS without unlocking."
            )
        finally:
            store.close()
        return

    if args.unlock_year:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            stats = store.unlock_year(args.year)
            if stats["total"] == 0:
                print(f"⚠️  No transactions in SQLite for {args.year} ({db_path}).")
                return
            print(
                f"🔓 Unlocked year {args.year}: updated={stats['updated']} "
                f"total={stats['total']} was={stats['before']} "
                f"(LOCKED → REVIEWED)"
            )
        finally:
            store.close()
        return

    if args.post_journals:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            if store.count_year(args.year) == 0:
                print(f"⚠️  No transactions in SQLite for {args.year} ({db_path}).")
                return
            stats = store.post_journals_for_year(
                args.year, locked_only=args.locked_only, replace=True
            )
            print(
                f"📗 Journals for {args.year}: posted={stats['posted']} "
                f"skipped={stats['skipped']} review_flagged={stats['review_flagged']} "
                f"(DRAFT scaffolding; not a balanced YE TB)"
            )
        finally:
            store.close()
        return

    reporting_tm: TransactionManager

    if args.regen_from_db:
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            if not args.skip_rules_sync:
                _sync_rules(store, parser, debug=args.debug)
            if store.count_year(args.year) == 0:
                print(f"⚠️  No transactions in SQLite for {args.year} ({db_path}).")
                return
            reporting_tm = store.load_year_as_manager(args.year)
            print(f"📘 ODS source: SQLite ({db_path}) — regen, no PDF parse")
        finally:
            store.close()

    elif args.ods_from_memory:
        reporting_tm = parser.parse()
        print("📘 ODS source: in-memory parse (--ods-from-memory)")
        if args.store_to_db:
            db_path = _require_db_path(parser)
            store = SQLiteWriter(db_path, debug=args.debug)
            try:
                if not args.skip_rules_sync:
                    _sync_rules(store, parser, debug=args.debug)
                n = store.write_year(reporting_tm, year=args.year)
                print(f"💾 Archived {n} transactions → {db_path}")
            finally:
                store.close()

    else:
        # Default cutover: parse → sync rules → SQLite → ODS from DB
        parsed_tm = parser.parse()
        db_path = _require_db_path(parser)
        store = SQLiteWriter(db_path, debug=args.debug)
        try:
            if not args.skip_rules_sync:
                _sync_rules(store, parser, debug=args.debug)
            n = store.write_year(parsed_tm, year=args.year)
            print(f"💾 Stored {n} transactions → {db_path}")
            reporting_tm = store.load_year_as_manager(args.year)
            print("📘 ODS source: SQLite (after store)")
        finally:
            store.close()

    transactions = reporting_tm.get_transactions_for_year(args.year)
    if not transactions:
        print(f"⚠️  No transactions found for {args.year}.")
        return

    print_classification_summary(transactions, args.year)
    writer.write_year(reporting_tm, args.year)
    print(f"✅ Done — processed {len(transactions)} transactions for {args.year}.")

    if args.review_report:
        out_dir = Path(output_path) if output_path else Path("./output")
        review_path = out_dir / f"review_items_{args.year}.csv"
        written = write_review_csv(transactions, review_path)
        print(f"📋 Review report: {written}")


if __name__ == "__main__":
    main()

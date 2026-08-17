#!/usr/bin/env python3
"""Tests for draft P&L / Balance Sheet builders."""

from __future__ import annotations

import unittest

from accounts.financial_statements import build_financial_statements
from accounts.trial_balance import TrialBalance, TrialBalanceLine


class TestFinancialStatements(unittest.TestCase):
    def test_farm_loss_and_bs_balances(self) -> None:
        # Opening: bank 1000 / capital 1000
        # Period: expense 400 from bank; employment income 200 to bank
        tb = TrialBalance(
            year=2024,
            lines=[
                TrialBalanceLine(
                    "1000",
                    "Bank",
                    opening_debit_cents=100_000,
                    period_debit_cents=20_000,
                    period_credit_cents=40_000,
                ),
                TrialBalanceLine(
                    "3000",
                    "Owner capital",
                    opening_credit_cents=100_000,
                ),
                TrialBalanceLine(
                    "6200",
                    "Motor expenses",
                    period_debit_cents=40_000,
                ),
                TrialBalanceLine(
                    "4300",
                    "Employment income",
                    period_credit_cents=20_000,
                ),
            ],
        )
        # TB: DR 100k-20k bank close 80k + exp 40k = 120k; CR capital 100k + emp 20k = 120k
        self.assertTrue(tb.closing_balanced())

        fs = build_financial_statements(tb)
        self.assertEqual(fs.profit_and_loss.farm_net_euros, -400.0)
        self.assertEqual(fs.profit_and_loss.trading_income_euros, 0.0)
        self.assertEqual(fs.profit_and_loss.expenses_euros, 400.0)
        # Employment not in farm P&L
        emp_labels = [
            r["label"] for r in fs.profit_and_loss.to_rows() if r.get("account_code") == "4300"
        ]
        self.assertEqual(emp_labels, [])

        bs = fs.balance_sheet
        self.assertTrue(bs.balanced)
        # Net assets = bank 800
        self.assertEqual(bs.net_assets_euros, 800.0)
        # Opening 1000 + employment 200 + farm (-400) = 800
        self.assertEqual(bs.closing_capital_euros, 800.0)

    def test_trading_income_on_pnl(self) -> None:
        tb = TrialBalance(
            year=2024,
            lines=[
                TrialBalanceLine("1000", "Bank", period_debit_cents=50_000),
                TrialBalanceLine(
                    "4200", "Other trading income", period_credit_cents=50_000
                ),
            ],
        )
        fs = build_financial_statements(tb)
        self.assertEqual(fs.profit_and_loss.trading_income_euros, 500.0)
        self.assertEqual(fs.profit_and_loss.farm_net_euros, 500.0)
        self.assertTrue(fs.balance_sheet.balanced)

    def test_losses_cf_note_total(self) -> None:
        from accounts.financial_statements import build_losses_cf_note

        rows = build_losses_cf_note(
            2024,
            farm_net_euros=-100_836.75,
            tax_loss_cf_euros=-197_207.0,
            ca_cf_euros=-12_871.0,
            employment_euros=74_537.40,
            tax_loss_source="Income Tax Submission 2023",
        )
        total = next(r for r in rows if r.get("section") == "total")
        self.assertEqual(total["amount"], 298_043.75)


if __name__ == "__main__":
    unittest.main()

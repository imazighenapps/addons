# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPrepaidAccrualPro(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.expense_account = cls.env["account.account"].search([], limit=1)
        if not cls.expense_account:
            cls.expense_account = cls.env["account.account"].create({
                "code": "650000", "name": "Test Expense",
            })
        cls.balance_account = cls.env["account.account"].create({
            "code": "486000", "name": "Test Prepaid",
        })
        cls.entry = cls.env["prepaid.deferred"].create({
            "name": "Test insurance",
            "type": "prepaid",
            "pl_account_id": cls.expense_account.id,
            "balance_account_id": cls.balance_account.id,
            "amount_total": 1200.0,
            "date_start": "2026-01-01",
            "date_end": "2026-03-31",
        })

    def test_schedule_sums_to_total(self):
        self.entry.action_generate_schedule()
        self.assertEqual(len(self.entry.line_ids), 3)
        self.assertAlmostEqual(
            sum(self.entry.line_ids.mapped("amount")), 1200.0, places=2)

    def test_post_next(self):
        self.entry.action_generate_schedule()
        self.entry.action_post_next()
        posted = self.entry.line_ids.filtered(lambda l: l.state == "posted")
        self.assertEqual(len(posted), 1)
        self.assertTrue(posted.move_id)
        self.assertEqual(posted.move_id.state, "posted")
        self.assertEqual(self.entry.state, "active")

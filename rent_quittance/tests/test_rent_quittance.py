# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestRentQuittance(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tenant = cls.env["res.partner"].create({
            "name": "Demo Tenant", "is_company": False,
        })
        cls.lease = cls.env["rent.lease"].create({
            "name": "Apartment - Demo Street",
            "tenant_id": cls.tenant.id,
            "property_name": "12 Demo Street, Apt 4",
            "date_start": "2026-01-01",
            "monthly_rent": 850.0,
            "monthly_charges": 90.0,
            "deposit_amount": 850.0,
            "payment_day": 5,
        })

    def test_total_monthly(self):
        self.assertEqual(self.lease.total_monthly, 940.0)

    def test_generate_current_receipt(self):
        self.lease.action_generate_current_receipt()
        self.assertEqual(len(self.lease.receipt_ids), 1)
        receipt = self.lease.receipt_ids[0]
        self.assertEqual(receipt.amount_total, 940.0)
        # idempotent: generating again creates nothing new
        self.lease.action_generate_current_receipt()
        self.assertEqual(len(self.lease.receipt_ids), 1)

    def test_issue_and_pay(self):
        self.lease.action_generate_current_receipt()
        receipt = self.lease.receipt_ids[0]
        receipt.action_issue()
        self.assertEqual(receipt.status, "issued")
        receipt.action_mark_paid()
        self.assertTrue(receipt.paid)
        self.assertEqual(receipt.status, "paid")
        self.assertTrue(receipt.paid_date)

    def test_create_invoice(self):
        journal = self.env["account.journal"].search(
            [("type", "=", "sale")], limit=1)
        if not journal:
            self.skipTest("no sales journal in test DB")
        self.lease.action_generate_current_receipt()
        receipt = self.lease.receipt_ids[0]
        receipt.action_create_invoice()
        self.assertTrue(receipt.invoice_id)
        self.assertEqual(receipt.invoice_id.state, "draft")

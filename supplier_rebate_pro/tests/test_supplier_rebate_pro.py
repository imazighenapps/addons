# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSupplierRebatePro(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Rebate Supplier", "is_company": True,
        })
        cls.agreement = cls.env["supplier.rebate.agreement"].create({
            "name": "Annual rebate 2026",
            "partner_id": cls.partner.id,
            "period_type": "annual",
            "date_start": "2026-01-01",
            "date_end": "2026-12-31",
            "tier_ids": [
                (0, 0, {"threshold_amount": 0.0, "rebate_rate": 2.0}),
                (0, 0, {"threshold_amount": 10000.0, "rebate_rate": 3.0}),
                (0, 0, {"threshold_amount": 50000.0, "rebate_rate": 4.5}),
            ],
        })

    def test_tier_rate(self):
        self.assertEqual(self.agreement._tier_rate(5000.0), 2.0)
        self.assertEqual(self.agreement._tier_rate(20000.0), 3.0)
        self.assertEqual(self.agreement._tier_rate(80000.0), 4.5)

    def test_accrual_amount(self):
        accrual = self.env["supplier.rebate.accrual"].create({
            "agreement_id": self.agreement.id,
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
            "base_amount": 20000.0,
            "rebate_rate": 3.0,
        })
        self.assertEqual(accrual.rebate_amount, 600.0)

    def test_period_annual(self):
        from datetime import date
        start, end = self.agreement._period_containing(date(2026, 6, 15))
        self.assertEqual(start, date(2026, 1, 1))
        self.assertEqual(end, date(2026, 12, 31))

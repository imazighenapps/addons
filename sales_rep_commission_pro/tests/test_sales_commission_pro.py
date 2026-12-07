# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSalesCommissionPro(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.seller = cls.env.user
        cls.partner = cls.env["res.partner"].create({"name": "Commission Customer"})
        _prod_vals = {"name": "Commission Service", "type": "service", "list_price": 100.0}
        _f = cls.env["product.product"]._fields
        if 'purchase_line_warn' in _f: _prod_vals['purchase_line_warn'] = 'no-message'
        if 'sale_line_warn' in _f: _prod_vals['sale_line_warn'] = 'no-message'
        cls.product = cls.env["product.product"].create(_prod_vals)
        cls.general_rule = cls.env["sales.commission.rule"].create({
            "name": "General rate", "seller_id": cls.seller.id, "rate": 5.0,
        })
        cls.specific_rule = cls.env["sales.commission.rule"].create({
            "name": "Key customer rate", "seller_id": cls.seller.id,
            "partner_id": cls.partner.id, "rate": 8.0,
        })
        cls.commission_run = cls.env["sales.commission.run"].create({
            "name": "Test run", "date_start": "2026-01-01", "date_end": "2026-01-31",
        })

    def test_most_specific_rule_wins(self):
        rule = self.commission_run._find_rule(self.seller, self.partner, self.product)
        self.assertEqual(rule, self.specific_rule)

    def test_general_rule_for_other_customer(self):
        other = self.env["res.partner"].create({"name": "Other Customer"})
        rule = self.commission_run._find_rule(self.seller, other, self.product)
        self.assertEqual(rule, self.general_rule)

    def test_entry_commission(self):
        journal = self.env["account.journal"].search([("type", "=", "sale")], limit=1)
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.partner.id,
            "journal_id": journal.id if journal else False,
            "invoice_line_ids": [(0, 0, {
                "product_id": self.product.id, "quantity": 1, "price_unit": 100.0,
            })],
        })
        entry = self.env["sales.commission.entry"].create({
            "run_id": self.commission_run.id,
            "seller_id": self.seller.id,
            "partner_id": self.partner.id,
            "move_id": move.id,
            "product_id": self.product.id,
            "base_amount": 1000.0,
            "rate": 5.0,
        })
        self.assertEqual(entry.commission_amount, 50.0)
        self.assertEqual(self.commission_run.total_amount, 50.0)

    def test_marginal_tiers(self):
        rule = self.env["sales.commission.rule"].create({
            "name": "Tiered rule", "seller_id": self.seller.id, "rate": 2.0,
            "tier_ids": [
                (0, 0, {"from_amount": 0.0, "rate": 2.0}),
                (0, 0, {"from_amount": 1000.0, "rate": 5.0}),
            ],
        })
        # 1000 at 2% + 500 at 5% = 20 + 25 = 45
        amount, eff_rate = self.commission_run._marginal_commission(rule, 0.0, 1500.0)
        self.assertAlmostEqual(amount, 45.0)
        self.assertAlmostEqual(eff_rate, 3.0)
        # starting above the second bracket: all at 5%
        amount2, eff2 = self.commission_run._marginal_commission(rule, 1500.0, 1000.0)
        self.assertAlmostEqual(amount2, 50.0)
        self.assertAlmostEqual(eff2, 5.0)
        # refund clawback at the top reached rate
        amount3, eff3 = self.commission_run._marginal_commission(rule, 1500.0, -500.0)
        self.assertAlmostEqual(amount3, -25.0)
        self.assertAlmostEqual(eff3, 5.0)

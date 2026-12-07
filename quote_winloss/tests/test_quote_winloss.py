# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestQuoteWinloss(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Customer'})
        cls.reason = cls.env['quote.lost.reason'].create({'name': 'Price too high'})
        prod_vals = {'name': 'Service', 'type': 'service', 'list_price': 50}
        _f = cls.env['product.product']._fields
        if 'purchase_line_warn' in _f: prod_vals['purchase_line_warn'] = 'no-message'
        if 'sale_line_warn' in _f: prod_vals['sale_line_warn'] = 'no-message'
        cls.product = cls.env['product.product'].create(prod_vals)

    def test_mark_lost_sets_reason_and_date(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1, 'price_unit': 50})],
        })
        order.quote_lost_reason_id = self.reason.id
        order.action_mark_quote_lost()
        self.assertEqual(order.state, 'cancel')
        self.assertEqual(order.quote_win_state, 'lost')
        self.assertTrue(order.quote_lost_date)

    def test_won_state(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1, 'price_unit': 50})],
        })
        order.action_confirm()
        self.assertEqual(order.quote_win_state, 'won')

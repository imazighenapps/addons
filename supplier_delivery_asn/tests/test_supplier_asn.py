# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged
from odoo import fields


@tagged("post_install", "-at_install")
class TestSupplierAsn(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'ASN Vendor', 'supplier_rank': 1})
        cls.product = cls.env['product.product'].create({'name': 'ASN Product', 'type': 'consu'})
        cls.po = cls.env['purchase.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {'product_id': cls.product.id, 'product_qty': 5, 'price_unit': 10, 'name': 'ASN Product', 'date_planned': fields.Datetime.now()})]
        })

    def test_01_create_and_confirm(self):
        asn = self.env['supplier.asn'].create({
            'partner_id': self.partner.id,
            'line_ids': [(0, 0, {'product_id': self.product.id, 'announced_qty': 5, 'purchase_id': self.po.id})],
        })
        self.assertEqual(asn.state, 'draft')
        asn.action_confirm()
        self.assertEqual(asn.state, 'confirmed')

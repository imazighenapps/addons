# -*- coding: utf-8 -*-
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestFacturxPro(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        country_be = cls.env['res.country'].search([('code', '=', 'BE')], limit=1)
        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Customer',
            'street': '1 Demo Street', 'zip': '1000', 'city': 'Brussels',
            'country_id': country_be.id if country_be else False,
            'vat': 'BE0123456789',
        })
        if not cls.env.company.vat:
            cls.env.company.write({
                'vat': 'BE0477472701', 'street': '1 Company Street',
                'zip': '1000', 'city': 'Brussels',
                'country_id': country_be.id if country_be else cls.env.company.country_id.id,
            })
        prod_vals = {'name': 'Service', 'type': 'service', 'list_price': 100.0}
        _f = cls.env['product.product']._fields
        if 'purchase_line_warn' in _f: prod_vals['purchase_line_warn'] = 'no-message'
        if 'sale_line_warn' in _f: prod_vals['sale_line_warn'] = 'no-message'
        cls.product = cls.env['product.product'].create(prod_vals)
        cls.journal = cls.env['account.journal'].search([('type', '=', 'sale')], limit=1)

    def test_facturx_xml_generation(self):
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner.id,
            'journal_id': self.journal.id,
            'invoice_line_ids': [(0, 0, {'product_id': self.product.id, 'quantity': 1, 'price_unit': 100.0})],
        })
        move.action_post()
        move.action_generate_facturx()
        self.assertEqual(move.facturx_state, 'generated')
        self.assertTrue(move.facturx_attachment_id)
        self.assertIn('<?xml', move.facturx_attachment_id.raw.decode('utf-8', errors='ignore'))

# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase

class TestFacturxPro(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Test Customer'})
        cls.product = cls.env['product.product'].create({'name': 'Service', 'type': 'service', 'list_price': 100.0})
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

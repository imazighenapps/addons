# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestInvoiceEpcQr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank = cls.env['res.bank'].create({'name': 'Test Bank', 'bic': 'TESTBICX'})
        bank_vals = {
            'partner_id': cls.env.company.partner_id.id,
            'bank_id': cls.bank.id,
        }
        # acc_number renamed to account_number in Odoo 20
        if 'acc_number' in cls.env['res.partner.bank']._fields:
            bank_vals['acc_number'] = 'BE68539007547034'
        else:
            bank_vals['account_number'] = 'BE68539007547034'
        cls.partner_bank = cls.env['res.partner.bank'].create(bank_vals)
        cls.partner = cls.env['res.partner'].create({'name': 'Customer'})
        cls.product = cls.env['product.product'].create({'name': 'Service', 'type': 'service', 'list_price': 100.0})
        cls.journal = cls.env['account.journal'].search([('type', '=', 'sale')], limit=1)

    def test_payload_generated(self):
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner.id,
            'partner_bank_id': self.partner_bank.id,
            'currency_id': self.env.ref('base.EUR').id,
            'journal_id': self.journal.id,
            'invoice_line_ids': [(0, 0, {'product_id': self.product.id, 'quantity': 1, 'price_unit': 100.0})],
        })
        move.action_post()
        self.assertTrue(move.epc_qr_payload)
        self.assertIn('BCD', move.epc_qr_payload)
        self.assertIn('SCT', move.epc_qr_payload)

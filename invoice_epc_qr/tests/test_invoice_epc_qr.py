# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestInvoiceEpcQr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Use an existing (trusted) company bank account when available:
        # newly created company bank accounts are not trusted by
        # account.move and would be rejected.
        cls.partner_bank = cls.env['res.partner.bank'].search([
            ('partner_id', '=', cls.env.company.partner_id.id)], limit=1)
        if not cls.partner_bank:
            cls.bank = cls.env['res.bank'].create({'name': 'Test Bank', 'bic': 'TESTBICX'})
            bank_vals = {
                'partner_id': cls.env.company.partner_id.id,
                'bank_id': cls.bank.id,
            }
            if 'acc_number' in cls.env['res.partner.bank']._fields:
                bank_vals['acc_number'] = 'BE68539007547034'
            else:
                bank_vals['account_number'] = 'BE68539007547034'
            cls.partner_bank = cls.env['res.partner.bank'].create(bank_vals)
        cls.partner = cls.env['res.partner'].create({'name': 'Customer'})
        prod_vals = {'name': 'Service', 'type': 'service', 'list_price': 100.0}
        _f = cls.env['product.product']._fields
        if 'purchase_line_warn' in _f: prod_vals['purchase_line_warn'] = 'no-message'
        if 'sale_line_warn' in _f: prod_vals['sale_line_warn'] = 'no-message'
        cls.product = cls.env['product.product'].create(prod_vals)
        cls.journal = cls.env['account.journal'].search([('type', '=', 'sale')], limit=1)

    def test_payload_generated(self):
        if not self.partner_bank:
            self.skipTest("no company bank account in test DB")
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

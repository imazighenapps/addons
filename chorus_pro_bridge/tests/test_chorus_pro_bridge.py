# -*- coding: utf-8 -*-
from unittest.mock import patch
from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError


class TestChorusProBridge(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Public Hospital',
            'chorus_public_entity': True,
            'chorus_service_code': 'SVC01',
            'chorus_engagement_code': 'EJ001',
            'chorus_recipient_code': 'REC001',
        })
        cls.product = cls.env['product.product'].create({'name': 'Service', 'type': 'service'})
        cls.move = cls.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': cls.partner.id,
            'invoice_line_ids': [(0, 0, {'product_id': cls.product.id, 'quantity': 1, 'price_unit': 100})],
        })
        cls.move.action_post()
        cls.connection = cls.env['chorus.pro.connection'].create({
            'name': 'Qualif',
            'environment': 'qualification',
            'client_id': 'id',
            'client_secret': 'secret',
            'technical_login': 'tech',
            'technical_password': 'pwd',
        })
        cls.connection.action_activate()

    def test_create_submission_from_invoice_defaults(self):
        sub = self.env['chorus.pro.submission'].create({
            'connection_id': self.connection.id,
            'move_id': self.move.id,
            'company_id': self.move.company_id.id,
        })
        self.assertEqual(sub.partner_id, self.partner)
        self.assertEqual(sub.engagement_code, 'EJ001')
        self.assertEqual(sub.service_code, 'SVC01')
        self.assertEqual(sub.amount_total, self.move.amount_total)

    def test_prepare_and_mock_submit_sync(self):
        sub = self.env['chorus.pro.submission'].create({
            'connection_id': self.connection.id,
            'move_id': self.move.id,
            'company_id': self.move.company_id.id,
        })
        sub.action_prepare()
        self.assertEqual(sub.state, 'ready')
        with patch('odoo.addons.chorus_pro_bridge.models.chorus_api.ChorusProClient.submit_invoice', return_value={'numeroFactureCPP': 'CPP123', 'statutCourant': 'DEPOSEE'}):
            sub.action_submit()
        self.assertEqual(sub.state, 'deposited')
        self.assertEqual(sub.chorus_number, 'CPP123')
        self.assertEqual(self.move.chorus_state, 'deposited')
        with patch('odoo.addons.chorus_pro_bridge.models.chorus_api.ChorusProClient.fetch_invoice_status', return_value={'statutCourant': 'REJETEE', 'motifRejet': 'Bad SIRET'}):
            sub.action_sync_status()
        self.assertEqual(sub.state, 'rejected')
        self.assertEqual(sub.rejection_reason, 'Bad SIRET')
        self.assertEqual(self.move.chorus_rejection_reason, 'Bad SIRET')

    def test_missing_engagement_blocks_prepare(self):
        sub = self.env['chorus.pro.submission'].create({
            'connection_id': self.connection.id,
            'move_id': self.move.id,
            'company_id': self.move.company_id.id,
            'engagement_code': False,
        })
        sub.engagement_code = False
        with self.assertRaises(UserError):
            sub.action_prepare()

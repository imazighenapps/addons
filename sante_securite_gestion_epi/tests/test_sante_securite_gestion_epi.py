# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class SanteSecuriteGestionEpiItemTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'ppe_name': 'Demo PPE Name 1',
        'category': 'head',
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['sante_securite_gestion_epi_item'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'closed')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')
        # cancel from a fresh record
        rec2 = self._create()
        if hasattr(rec2, 'action_cancel'):
            rec2.action_cancel()
            self.assertEqual(rec2.state, 'cancelled')

    def test_constraint_stock_qty(self):
        with self.assertRaises(Exception):
            self.env['sante_securite_gestion_epi_item'].create({
            'name': 'Test-001',
            'ppe_name': 'Demo PPE Name 1',
            'category': 'head',
            'company_id': self.env.company.id,
            'stock_qty': -1,
            })


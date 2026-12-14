# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class QualiteGestionEchantillonnagePlanTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'standard': 'iso_2859_1',
        'inspection_level': 'general_ii',
        'lot_size_min': 1,
        'lot_size_max': 500,
        'aql': '1.0',
        'sample_size': 50,
        'acceptance_number': 1,
        'rejection_number': 2,
        'company_id': self.env.company.id,
        'user_id': self.env.user.id,
        }
        vals.update(extra)
        return self.env['qualite_gestion_echantillonnage_plan'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'done')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')
        # cancel from a fresh record
        rec2 = self._create()
        if hasattr(rec2, 'action_cancel'):
            rec2.action_cancel()
            self.assertEqual(rec2.state, 'cancelled')


# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class EnergieGestionCvcUnitTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        }
        vals.update(extra)
        return self.env['energie_gestion_cvc_unit'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'decommissioned')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_cooling_capacity_kw(self):
        with self.assertRaises(Exception):
            self.env['energie_gestion_cvc_unit'].create({
            'name': 'Test-001',
            'cooling_capacity_kw': -1,
            })


# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class LogistiqueGestionEmplacementEntrepotLocationTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'warehouse': 'Demo Warehouse 1',
        'zone': 'Demo Zone 1',
        'location_type': 'picking',
        'max_pallets': 1,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['logistique_gestion_emplacement_entrepot_location'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'blocked')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_max_pallets(self):
        with self.assertRaises(Exception):
            self.env['logistique_gestion_emplacement_entrepot_location'].create({
            'name': 'Test-001',
            'warehouse': 'Demo Warehouse 1',
            'zone': 'Demo Zone 1',
            'location_type': 'picking',
            'max_pallets': -1,
            'company_id': self.env.company.id,
            })


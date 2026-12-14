# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class EnvironnementGestionEfficaciteEnergetiqueAssetTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'asset_name': 'Demo Asset Name 1',
        'site': 'Demo Site 1',
        'energy_source': 'electricity',
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['environnement_gestion_efficacite_energetique_asset'].create(vals)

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

    def test_constraint_baseline_kwh(self):
        with self.assertRaises(Exception):
            self.env['environnement_gestion_efficacite_energetique_asset'].create({
            'name': 'Test-001',
            'asset_name': 'Demo Asset Name 1',
            'site': 'Demo Site 1',
            'energy_source': 'electricity',
            'responsible_id': self.env.user.id,
            'company_id': self.env.company.id,
            'baseline_kwh': -1,
            })


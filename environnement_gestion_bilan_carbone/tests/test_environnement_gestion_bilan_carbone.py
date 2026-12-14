# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class EnvironnementGestionBilanCarboneEmissionFactorTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'scope': 'scope_1',
        'category': 'stationary_combustion',
        'unit': 'l',
        'factor_kgco2e': 10.0,
        'source': 'ademe',
        }
        vals.update(extra)
        return self.env['environnement_gestion_bilan_carbone_emission_factor'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'published')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_factor_kgco2e(self):
        with self.assertRaises(Exception):
            self.env['environnement_gestion_bilan_carbone_emission_factor'].create({
            'name': 'Test-001',
            'scope': 'scope_1',
            'category': 'stationary_combustion',
            'unit': 'l',
            'factor_kgco2e': -1,
            'source': 'ademe',
            })


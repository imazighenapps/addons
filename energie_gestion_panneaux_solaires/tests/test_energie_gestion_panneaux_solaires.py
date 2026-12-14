# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class EnergieGestionPanneauxSolairesPlantTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'plant_name': 'Demo Plant Name 1',
        'site': 'Demo Site 1',
        'installed_power_kwp': 10.0,
        'panel_count': 1,
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['energie_gestion_panneaux_solaires_plant'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'offline')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_installed_power_kwp(self):
        with self.assertRaises(Exception):
            self.env['energie_gestion_panneaux_solaires_plant'].create({
            'name': 'Test-001',
            'plant_name': 'Demo Plant Name 1',
            'site': 'Demo Site 1',
            'installed_power_kwp': -1,
            'panel_count': 1,
            'responsible_id': self.env.user.id,
            'company_id': self.env.company.id,
            })


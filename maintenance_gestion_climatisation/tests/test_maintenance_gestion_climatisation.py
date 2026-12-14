# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class MaintenanceGestionClimatisationAcUnitTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'serial_number': 'Demo Serial Number 1',
        'unit_type': 'split',
        'site_location': 'Demo Site Location 1',
        'cooling_capacity_kw': 10.0,
        'refrigerant_type': 'r410a',
        'company_id': self.env.company.id,
        'user_id': self.env.user.id,
        }
        vals.update(extra)
        return self.env['maintenance_gestion_climatisation_ac_unit'].create(vals)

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
            self.env['maintenance_gestion_climatisation_ac_unit'].create({
            'name': 'Test-001',
            'serial_number': 'Demo Serial Number 1',
            'unit_type': 'split',
            'site_location': 'Demo Site Location 1',
            'cooling_capacity_kw': -1,
            'refrigerant_type': 'r410a',
            'company_id': self.env.company.id,
            'user_id': self.env.user.id,
            })


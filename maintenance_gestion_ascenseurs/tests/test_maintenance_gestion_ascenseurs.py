# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class MaintenanceGestionAscenseursLiftTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'serial_number': 'Demo Serial Number 1',
        'drive_type': 'traction',
        'rated_load_kg': 1,
        'speed_m_s': 10.0,
        'company_id': self.env.company.id,
        'user_id': self.env.user.id,
        }
        vals.update(extra)
        return self.env['maintenance_gestion_ascenseurs_lift'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'retired')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_rated_load_kg(self):
        with self.assertRaises(Exception):
            self.env['maintenance_gestion_ascenseurs_lift'].create({
            'name': 'Test-001',
            'serial_number': 'Demo Serial Number 1',
            'drive_type': 'traction',
            'rated_load_kg': -1,
            'speed_m_s': 10.0,
            'company_id': self.env.company.id,
            'user_id': self.env.user.id,
            })


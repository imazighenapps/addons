# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class MaintenanceGestionLubrificationPointTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'equipment_name': 'Demo Equipment 1',
        'point_name': 'Demo Lubrication Point 1',
        'lubricant': 'Demo Lubricant 1',
        'method': 'grease',
        'frequency_days': 1,
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['maintenance_gestion_lubrification_point'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'inactive')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_quantity_ml(self):
        with self.assertRaises(Exception):
            self.env['maintenance_gestion_lubrification_point'].create({
            'name': 'Test-001',
            'equipment_name': 'Demo Equipment 1',
            'point_name': 'Demo Lubrication Point 1',
            'lubricant': 'Demo Lubricant 1',
            'method': 'grease',
            'frequency_days': 1,
            'responsible_id': self.env.user.id,
            'company_id': self.env.company.id,
            'quantity_ml': -1,
            })


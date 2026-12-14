# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class MaintenanceGestionInterventionsRequestTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'equipment_name': 'Demo Equipment 1',
        'requested_by': self.env.user.id,
        'priority': 'medium',
        'maintenance_type': 'corrective',
        'technician_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['maintenance_gestion_interventions_request'].create(vals)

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

    def test_constraint_duration_hours(self):
        with self.assertRaises(Exception):
            self.env['maintenance_gestion_interventions_request'].create({
            'name': 'Test-001',
            'equipment_name': 'Demo Equipment 1',
            'requested_by': self.env.user.id,
            'priority': 'medium',
            'maintenance_type': 'corrective',
            'technician_id': self.env.user.id,
            'company_id': self.env.company.id,
            'duration_hours': -1,
            })


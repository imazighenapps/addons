# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class EnvironnementGestionConsommationDEauMeterTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'meter_name': 'Demo Meter Name 1',
        'location': 'Demo Location 1',
        'meter_type': 'potable',
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['environnement_gestion_consommation_d_eau_meter'].create(vals)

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

    def test_constraint_alert_threshold_m3(self):
        with self.assertRaises(Exception):
            self.env['environnement_gestion_consommation_d_eau_meter'].create({
            'name': 'Test-001',
            'meter_name': 'Demo Meter Name 1',
            'location': 'Demo Location 1',
            'meter_type': 'potable',
            'responsible_id': self.env.user.id,
            'company_id': self.env.company.id,
            'alert_threshold_m3': -1,
            })


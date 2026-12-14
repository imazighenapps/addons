# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class MaintenanceGestionEtalonnageInstrumentTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'serial_number': 'Demo Serial Number 1',
        'instrument_type': 'caliper',
        'measurement_range_min': 0.0,
        'measurement_range_max': 100.0,
        'resolution': 10.0,
        'tolerance': 10.0,
        'calibration_interval_months': 12,
        'company_id': self.env.company.id,
        'user_id': self.env.user.id,
        }
        vals.update(extra)
        return self.env['maintenance_gestion_etalonnage_instrument'].create(vals)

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


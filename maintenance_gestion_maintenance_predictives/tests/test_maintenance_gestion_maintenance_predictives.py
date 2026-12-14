# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class MaintenanceGestionMaintenancePredictivesAssetTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'asset_name': 'Demo Asset Name 1',
        'sensor_type': 'vibration',
        'warning_threshold': 50.0,
        'critical_threshold': 80.0,
        'unit': 'Demo Unit 1',
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['maintenance_gestion_maintenance_predictives_asset'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'stopped')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')


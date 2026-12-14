# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class MaintenanceGestionParcMachineMachineTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'machine_name': 'Demo Machine Name 1',
        'criticality': 'low',
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['maintenance_gestion_parc_machine_machine'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'scrapped')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_expected_mtbf_hours(self):
        with self.assertRaises(Exception):
            self.env['maintenance_gestion_parc_machine_machine'].create({
            'name': 'Test-001',
            'machine_name': 'Demo Machine Name 1',
            'criticality': 'low',
            'company_id': self.env.company.id,
            'expected_mtbf_hours': -1,
            })


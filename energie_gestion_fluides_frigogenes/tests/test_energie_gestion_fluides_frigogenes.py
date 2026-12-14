# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class EnergieGestionFluidesFrigogenesEquipmentTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'equipment_name': 'Demo Equipment Name 1',
        'location': 'Demo Location 1',
        'refrigerant_type': 'r410a',
        'gwp': 1,
        'nominal_charge_kg': 10.0,
        'leak_test_frequency_months': 12,
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['energie_gestion_fluides_frigogenes_equipment'].create(vals)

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

    def test_constraint_nominal_charge_kg(self):
        with self.assertRaises(Exception):
            self.env['energie_gestion_fluides_frigogenes_equipment'].create({
            'name': 'Test-001',
            'equipment_name': 'Demo Equipment Name 1',
            'location': 'Demo Location 1',
            'refrigerant_type': 'r410a',
            'gwp': 1,
            'nominal_charge_kg': -1,
            'leak_test_frequency_months': 12,
            'responsible_id': self.env.user.id,
            'company_id': self.env.company.id,
            })


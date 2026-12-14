# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class EnvironnementGestionDechetsStreamTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'waste_name': 'Demo Waste Name 1',
        'waste_code': 'Demo Waste Code (EWC) 1',
        'waste_category': 'non_hazardous',
        'producer_site': 'Demo Producer Site 1',
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['environnement_gestion_dechets_stream'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'suspended')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_max_storage_days(self):
        with self.assertRaises(Exception):
            self.env['environnement_gestion_dechets_stream'].create({
            'name': 'Test-001',
            'waste_name': 'Demo Waste Name 1',
            'waste_code': 'Demo Waste Code (EWC) 1',
            'waste_category': 'non_hazardous',
            'producer_site': 'Demo Producer Site 1',
            'responsible_id': self.env.user.id,
            'company_id': self.env.company.id,
            'max_storage_days': -1,
            })


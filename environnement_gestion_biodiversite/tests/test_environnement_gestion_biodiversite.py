# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class EnvironnementGestionBiodiversiteSiteTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'site_name': 'Demo Site Name 1',
        'location': 'Demo Location 1',
        'area_ha': 10.0,
        'habitat_type': 'forest',
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['environnement_gestion_biodiversite_site'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'closed')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_area_ha(self):
        with self.assertRaises(Exception):
            self.env['environnement_gestion_biodiversite_site'].create({
            'name': 'Test-001',
            'site_name': 'Demo Site Name 1',
            'location': 'Demo Location 1',
            'area_ha': -1,
            'habitat_type': 'forest',
            'responsible_id': self.env.user.id,
            'company_id': self.env.company.id,
            })


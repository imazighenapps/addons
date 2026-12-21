# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class LogistiqueGestionChaineDuFroidEnclosureTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'enclosure_name': 'Demo Enclosure Name 1',
        'location': 'Demo Location 1',
        'enclosure_type': 'cold_room',
        'target_min_c': -20.0,
        'target_max_c': -5.0,
        'responsible_id': self.env.user.id,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['logistique_gestion_chaine_du_froid_enclosure'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'out_of_service')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')


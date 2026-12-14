# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class SanteSecuriteGestionPremiersSecoursRescuerTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'employee_name': 'Demo Employee Name 1',
        'location': 'Demo Work Location 1',
        'certification_date': '2026-01-15',
        'expiry_date': '2026-01-15',
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['sante_securite_gestion_premiers_secours_rescuer'].create(vals)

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
        # cancel from a fresh record
        rec2 = self._create()
        if hasattr(rec2, 'action_cancel'):
            rec2.action_cancel()
            self.assertEqual(rec2.state, 'cancelled')


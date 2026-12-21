# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class QualiteGestionAuditsFournisseursSupplierTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'partner_id': self.env['res.partner'].search([], limit=1).id,
        'audit_frequency_months': 12,
        'company_id': self.env.company.id,
        'user_id': self.env.user.id,
        }
        vals.update(extra)
        return self.env['qualite_gestion_audits_fournisseurs_supplier'].create(vals)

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


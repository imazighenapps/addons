# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class LogistiqueGestionBonsDeLivraisonDeliveryTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'partner_id': self.env['res.partner'].search([], limit=1).id,
        'origin': 'Demo Origin 1',
        'destination': 'Demo Destination 1',
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['logistique_gestion_bons_de_livraison_delivery'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'delivered')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')
        # cancel from a fresh record
        rec2 = self._create()
        if hasattr(rec2, 'action_cancel'):
            rec2.action_cancel()
            self.assertEqual(rec2.state, 'cancelled')

    def test_constraint_total_packages(self):
        with self.assertRaises(Exception):
            self.env['logistique_gestion_bons_de_livraison_delivery'].create({
            'name': 'Test-001',
            'partner_id': self.env['res.partner'].search([], limit=1).id,
            'origin': 'Demo Origin 1',
            'destination': 'Demo Destination 1',
            'company_id': self.env.company.id,
            'total_packages': -1,
            })


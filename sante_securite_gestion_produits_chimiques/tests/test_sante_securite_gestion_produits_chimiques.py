# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class SanteSecuriteGestionProduitsChimiquesProductTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'product_name': 'Demo Product Name 1',
        'hazard_class': 'flammable',
        'storage_location': 'Demo Storage Location 1',
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['sante_securite_gestion_produits_chimiques_product'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'approved')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_quantity_l(self):
        with self.assertRaises(Exception):
            self.env['sante_securite_gestion_produits_chimiques_product'].create({
            'name': 'Test-001',
            'product_name': 'Demo Product Name 1',
            'hazard_class': 'flammable',
            'storage_location': 'Demo Storage Location 1',
            'company_id': self.env.company.id,
            'quantity_l': -1,
            })


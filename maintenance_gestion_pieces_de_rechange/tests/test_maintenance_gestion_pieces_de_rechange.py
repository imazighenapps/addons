# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class MaintenanceGestionPiecesDeRechangePartTests(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def _create(self, **extra):
        vals = {
        'name': 'Test-001',
        'part_name': 'Demo Part Name 1',
        'part_number': 'Demo Part Number 1',
        'stock_qty': 0,
        'min_qty': 1,
        'company_id': self.env.company.id,
        }
        vals.update(extra)
        return self.env['maintenance_gestion_pieces_de_rechange_part'].create(vals)

    def test_create(self):
        rec = self._create()
        self.assertTrue(rec.id)
        self.assertTrue(rec.name)

    def test_state_flow(self):
        rec = self._create()
        self.assertEqual(rec.state, 'draft')
        if hasattr(rec, 'action_done'):
            rec.action_done()
            self.assertEqual(rec.state, 'obsolete')
            self.assertNotEqual(rec.state, 'draft')
        if hasattr(rec, 'action_reset'):
            rec.action_reset()
            self.assertEqual(rec.state, 'draft')

    def test_constraint_stock_qty(self):
        with self.assertRaises(Exception):
            self.env['maintenance_gestion_pieces_de_rechange_part'].create({
            'name': 'Test-001',
            'part_name': 'Demo Part Name 1',
            'part_number': 'Demo Part Number 1',
            'stock_qty': -1,
            'min_qty': 1,
            'company_id': self.env.company.id,
            })


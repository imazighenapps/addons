# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

@tagged('post_install','-at_install')
class TestEcoFlowProV2(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tmpl = cls.env['product.template'].create({'name':'ECO V2 Table','type':'consu','is_storable':True})
        cls.comp = cls.env['product.product'].create({'name':'ECO V2 Bolt','type':'consu','is_storable':True})
        cls.bom = cls.env['mrp.bom'].create({'product_tmpl_id':cls.tmpl.id,'product_qty':1.0,
            'bom_line_ids':[(0,0,{'product_id':cls.comp.id,'product_qty':1.0})]})

    def _eco(self):
        eco = self.env['eco.request'].create({'title':'V2 Change','product_tmpl_id':self.tmpl.id,'bom_id':self.bom.id})
        self.env['eco.line'].create({'eco_id':eco.id,'change_type':'change','component_id':self.comp.id,'old_qty':1.0,'new_qty':2.0})
        return eco

    def test_snapshot_created(self):
        eco = self._eco()
        self.assertTrue(eco.snapshot_ids)

    def test_governance_blocks_apply(self):
        eco = self._eco()
        eco.action_generate_impact_matrix()
        # affected objects exist and are not confirmed -> block
        eco.action_submit()
        with self.assertRaises(UserError):
            eco.action_approve()
        for obj in eco.affected_object_ids:
            obj.action_confirm()
        eco.action_approve()
        # required approvals pending
        with self.assertRaises(UserError):
            eco.action_apply()
        for ap in eco.approval_ids.filtered(lambda a:a.required):
            ap.action_approve()
        eco.action_apply()
        self.assertEqual(eco.state,'applied')
        self.assertTrue(any('No MO/PO were modified automatically' in (m.body or '') for m in eco.message_ids))

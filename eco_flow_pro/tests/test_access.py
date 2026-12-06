# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged

MODELS = ['eco.request','eco.line','eco.impact','eco.affected.object','eco.approval','eco.task','eco.snapshot']

@tagged('post_install','-at_install')
class TestEcoFlowProAccess(TransactionCase):
    def test_models_exist(self):
        for m in MODELS:
            self.assertIn(m, self.env)

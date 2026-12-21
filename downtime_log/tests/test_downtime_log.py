# -*- coding: utf-8 -*-
from datetime import datetime
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDowntime(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.machine = cls.env["downtime.machine"].create({
            "name": "Press A",
            "code": "PRS-A",
            "planned_minutes": 480,
        })
        cls.category = cls.env['downtime.category'].create({'name': 'Mechanical'})
        cls.cause = cls.env['downtime.cause'].create({'name': 'Bearing failure', 'category_id': cls.category.id})
        cls.rule = cls.env['downtime.loss.rule'].create({'name': 'Press loss', 'quantity_per_hour': 10, 'cost_per_hour': 100})

    def _event(self, **vals):
        defaults = {
            "name": "DT/TEST/0001",
            "machine_id": self.machine.id,
            "reason": "Power loss",
            "start_at": datetime(2026, 11, 10, 8, 0, 0),
            "end_at": datetime(2026, 11, 10, 9, 0, 0),
            "state": "draft",
        }
        defaults.update(vals)
        return self.env["downtime.event"].create(defaults)

    def test_01_duration_and_close(self):
        event = self._event(state='confirmed')
        self.assertEqual(event.duration_minutes, 60.0)
        event.action_close()
        self.assertEqual(event.state, 'closed')

    def test_02_loss_computation(self):
        event = self._event(state='confirmed', cause_id=self.cause.id, loss_rule_id=self.rule.id)
        self.assertEqual(event.loss_quantity, 10.0)
        self.assertEqual(event.loss_cost, 100.0)

    def test_03_overlap_blocked(self):
        self._event(name='DT1', state='confirmed')
        with self.assertRaises(ValidationError):
            self._event(name='DT2', start_at=datetime(2026,11,10,8,30,0), end_at=datetime(2026,11,10,9,30,0), state='confirmed')

    def test_04_workflow(self):
        event = self._event(state='draft', cause_id=self.cause.id)
        event.action_confirm()
        self.assertEqual(event.state, 'confirmed')
        event.action_close()
        event.action_analyze()
        self.assertEqual(event.state, 'analyzed')

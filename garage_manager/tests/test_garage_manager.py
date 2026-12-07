# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestGarageManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Test Driver",
            "email": "driver@example.com",
            "customer_rank": 1,
        })
        cls.vehicle = cls.env["garage.vehicle"].create({
            "plate": "TEST 001",
            "make": "Test",
            "model": "Car",
            "year": 2022,
            "customer_id": cls.partner.id,
            "mileage": 10000,
        })

    def _make_order(self, **vals):
        values = {
            "vehicle_id": self.vehicle.id,
            "mileage_in": 10000,
        }
        values.update(vals)
        return self.env["garage.repair.order"].create(values)

    def _add_lines(self, order):
        self.env["garage.order.line"].create([{
            "order_id": order.id,
            "line_type": "labor",
            "description": "Labour",
            "quantity": 2,
            "price_unit": 50.0,
        }, {
            "order_id": order.id,
            "line_type": "part",
            "description": "Part",
            "quantity": 1,
            "price_unit": 30.0,
        }])

    def test_sequence_and_totals(self):
        order = self._make_order()
        self.assertNotEqual(order.name, "New")
        self.assertTrue(order.name.startswith("RO/"))
        self._add_lines(order)
        self.assertEqual(order.amount_labor, 100.0)
        self.assertEqual(order.amount_parts, 30.0)
        self.assertEqual(order.amount_untaxed, 130.0)
        self.assertEqual(order.amount_total, 130.0)

    def test_inspection_generation(self):
        order = self._make_order()
        order.action_start_inspection()
        self.assertEqual(order.state, "inspection")
        count = self.env["garage.checklist.item"].search_count([])
        self.assertEqual(len(order.inspection_ids), count)
        order.inspection_ids[0].result = "ok"
        self.assertGreater(order.inspection_progress, 0)

    def test_workflow_guards(self):
        order = self._make_order()
        with self.assertRaises(UserError):
            order.action_send_estimate()
        self._add_lines(order)
        order.action_send_estimate()
        self.assertEqual(order.state, "estimate")
        with self.assertRaises(UserError):
            order.action_start_repair()
        order.action_approve()
        self.assertEqual(order.state, "approved")
        self.assertTrue(order.approved_date)
        order.action_start_repair()
        order.action_quality_check()
        with self.assertRaises(UserError):
            order.action_mark_ready()
        order.qc_done = True
        order.action_mark_ready()
        self.assertEqual(order.state, "ready")
        order.action_deliver()
        self.assertEqual(order.state, "delivered")
        self.assertTrue(order.delivered_date)

    def test_invoice_creation(self):
        order = self._make_order()
        self._add_lines(order)
        order.action_send_estimate()
        order.action_approve()
        order.action_start_repair()
        order.action_quality_check()
        order.qc_done = True
        order.action_mark_ready()
        order.action_deliver()
        order.action_create_invoice()
        self.assertEqual(order.state, "invoiced")
        self.assertTrue(order.invoice_id)
        self.assertEqual(order.invoice_id.move_type, "out_invoice")
        self.assertEqual(len(order.invoice_id.invoice_line_ids), 2)
        self.assertEqual(order.invoice_id.amount_untaxed, 130.0)
        with self.assertRaises(UserError):
            order.action_create_invoice()

    def test_invoice_blocked_before_approval(self):
        order = self._make_order()
        self._add_lines(order)
        with self.assertRaises(UserError):
            order.action_create_invoice()

    def test_estimate_reminder_cron(self):
        # Avoid interference from demo data.
        self.env["garage.repair.order"].search([
            ("state", "=", "estimate"),
            ("reminder_sent", "=", False),
        ]).write({"reminder_sent": True})
        order = self._make_order()
        self._add_lines(order)
        order.action_send_estimate()
        order.estimate_sent_date = fields.Datetime.now() - timedelta(days=3)
        order.reminder_sent = False
        mails_before = self.env["mail.mail"].search_count([])
        self.env["garage.repair.order"].cron_estimate_followup()
        self.assertTrue(order.reminder_sent)
        self.assertEqual(
            self.env["mail.mail"].search_count([]), mails_before + 1)

    def test_delivery_reminder_cron(self):
        order = self._make_order()
        self._add_lines(order)
        order.action_send_estimate()
        order.action_approve()
        order.action_start_repair()
        order.action_quality_check()
        order.qc_done = True
        order.action_mark_ready()
        order.ready_date = fields.Datetime.now() - timedelta(days=3)
        self.env["garage.repair.order"].cron_delivery_followup()
        self.assertTrue(order.delivery_reminder_sent)

    def test_dashboard(self):
        order = self._make_order()
        self._add_lines(order)
        order.action_send_estimate()
        data = self.env["garage.repair.order"].get_dashboard_data()
        self.assertGreaterEqual(data["counts"]["estimate"], 1)
        self.assertIn("activity", data)
        self.assertEqual(len(data["activity"]), 14)
        self.assertTrue(any(row["id"] == order.id
                            for row in data["pending_estimates"]))

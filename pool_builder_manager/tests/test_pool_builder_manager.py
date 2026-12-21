# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPoolBuilderManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({
            "name": "Test Customer", "email": "customer@example.com",
            "customer_rank": 1,
        })

    def _make_project(self, **vals):
        values = {
            "project_title": "Test Pool",
            "customer_id": self.customer.id,
            "site_address": "1 Test Street",
            "pool_type": "in_ground",
            "length_m": 10.0,
            "width_m": 4.0,
            "depth_avg_m": 1.5,
            "warranty_months": 24,
            "date_start": fields.Date.context_today(
                self.env["pool.project"]) + timedelta(days=7),
            "handover_planned": fields.Date.context_today(
                self.env["pool.project"]) + timedelta(days=40),
        }
        values.update(vals)
        return self.env["pool.project"].create(values)

    def _add_line(self, project, price=10000.0):
        return self.env["pool.project.line"].create({
            "project_id": project.id,
            "line_type": "structure",
            "description": "Shell",
            "quantity": 1,
            "price_unit": price,
        })

    def test_sequence_and_volume(self):
        project = self._make_project()
        self.assertTrue(project.name.startswith("POOL/"))
        self.assertEqual(project.volume_m3, 60.0)

    def test_confirm_generates_stages_and_milestones(self):
        project = self._make_project()
        self._add_line(project, 10000.0)
        project.action_confirm()
        self.assertEqual(project.state, "confirmed")
        self.assertEqual(len(project.stage_ids), 7)
        self.assertEqual(len(project.milestone_ids), 3)
        total = sum(project.milestone_ids.mapped("amount"))
        self.assertAlmostEqual(total, 10000.0, places=2)
        self.assertEqual(project.milestone_ids[0].amount, 3000.0)

    def test_confirm_requires_lines(self):
        project = self._make_project()
        with self.assertRaises(UserError):
            project.action_confirm()

    def test_commission_requires_all_stages_done(self):
        project = self._make_project()
        self._add_line(project)
        project.action_confirm()
        project.action_start_construction()
        with self.assertRaises(UserError):
            project.action_commission()
        project.stage_ids.write({"done": True})
        project.action_commission()
        self.assertEqual(project.state, "commissioned")

    def test_handover_gate_and_pool_creation(self):
        project = self._make_project()
        self._add_line(project)
        project.action_confirm()
        project.action_start_construction()
        project.stage_ids.write({"done": True})
        project.action_commission()
        with self.assertRaises(UserError):
            project.action_handover()  # milestones due are unpaid
        project.milestone_ids.write({"paid": True})
        project.action_handover()
        self.assertEqual(project.state, "handed_over")
        self.assertTrue(project.pool_id)
        self.assertEqual(project.pool_id.customer_id, self.customer)
        self.assertTrue(project.warranty_expiry)

    def test_invoice_after_handover(self):
        project = self._make_project()
        self._add_line(project, 12000.0)
        with self.assertRaises(UserError):
            project.action_create_invoice()
        project.action_confirm()
        project.action_start_construction()
        project.stage_ids.write({"done": True})
        project.action_commission()
        project.milestone_ids.write({"paid": True})
        project.action_handover()
        project.action_create_invoice()
        self.assertTrue(project.invoice_id)
        self.assertEqual(project.invoice_id.amount_untaxed, 12000.0)
        with self.assertRaises(UserError):
            project.action_create_invoice()

    def test_milestone_reminder_cron(self):
        self.env["pool.milestone"].search([
            ("reminder_sent", "=", False),
        ]).write({"reminder_sent": True, "paid": True})
        project = self._make_project()
        self._add_line(project)
        project.action_confirm()
        mails_before = self.env["mail.mail"].search_count([])
        self.env["pool.project"].cron_milestone_reminders()
        due = project.milestone_ids.filtered(lambda m: not m.paid)
        self.assertTrue(due and all(m.reminder_sent for m in due.filtered(
            lambda m: m.due_date and m.due_date <=
            fields.Date.context_today(self.env["pool.project"]) + timedelta(days=14))))
        self.assertGreater(self.env["mail.mail"].search_count([]), mails_before)

    def test_dashboard(self):
        self._make_project()
        data = self.env["pool.project"].get_dashboard_data()
        self.assertGreaterEqual(data["counts"]["draft"], 1)
        self.assertEqual(len(data["activity"]), 14)
        self.assertIn("pools_built", data)

# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCamperRentalManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({
            "name": "Test Renter", "email": "renter@example.com",
            "customer_rank": 1,
        })
        cls.vehicle = cls.env["camper.vehicle"].create({
            "plate": "TEST 001",
            "make": "Test",
            "model": "Camper",
            "year": 2023,
            "berths": 4,
            "mileage": 10000,
            "daily_rate": 100.0,
            "weekly_rate": 600.0,
        })
        cls.start = fields.Datetime.now().replace(
            hour=10, minute=0, second=0, microsecond=0) + timedelta(days=30)

    def _make_rental(self, vehicle=None, start=None, days=7, **vals):
        start = start or self.start
        values = {
            "vehicle_id": (vehicle or self.vehicle).id,
            "customer_id": self.customer.id,
            "date_pickup": start,
            "date_return": start + timedelta(days=days),
            "license_number": "LIC-1",
            "license_expiry": (fields.Datetime.now() + timedelta(days=365)).date(),
            "deposit_amount": 500.0,
        }
        values.update(vals)
        return self.env["camper.rental"].create(values)

    def test_sequence_and_pricing_fields(self):
        rental = self._make_rental()
        self.assertTrue(rental.name.startswith("RENT/"))
        self.assertEqual(rental.rental_days, 7.0)
        # Simulate the pricing onchange result used by the UI.
        rental._onchange_pricing()
        self.assertEqual(rental.base_amount, 600.0)

    def test_overlap_guard(self):
        self._make_rental()
        with self.assertRaises(ValidationError):
            self._make_rental(start=self.start + timedelta(days=3), days=7)
        # A later, non-overlapping rental is fine.
        later = self._make_rental(start=self.start + timedelta(days=20))
        self.assertTrue(later.id)

    def test_handover_guards(self):
        rental = self._make_rental()
        with self.assertRaises(UserError):
            rental.action_handover()
        rental.action_confirm()
        with self.assertRaises(UserError):
            rental.action_handover()  # deposit not recorded yet
        rental.deposit_received = True
        rental.mileage_out = 10000
        rental.action_handover()
        self.assertEqual(rental.state, "handed_over")
        self.assertEqual(rental.vehicle_id.status, "rented")
        items = self.env["camper.checklist.item"].search_count([])
        self.assertEqual(len(rental.handover_line_ids), items)
        rental.handover_line_ids[0].result = "ok"
        self.assertGreater(rental.handover_progress, 0)

    def test_expired_license_blocks_handover(self):
        rental = self._make_rental()
        rental.action_confirm()
        rental.deposit_received = True
        rental.license_expiry = (fields.Datetime.now() - timedelta(days=1)).date()
        with self.assertRaises(UserError):
            rental.action_handover()

    def test_return_km_overage_and_invoice(self):
        rental = self._make_rental()
        rental.action_confirm()
        rental.deposit_received = True
        rental.mileage_out = 10000
        rental.included_km = 500
        rental.price_extra_km = 0.25
        rental.action_handover()
        rental.mileage_in = 10800
        rental.action_return()
        self.assertEqual(rental.state, "returned")
        self.assertEqual(rental.km_used, 800)
        self.assertEqual(rental.km_overage_qty, 300)
        overage = rental.line_ids.filtered(
            lambda l: l.line_type == "km_overage")
        self.assertTrue(overage)
        self.assertEqual(overage.price_subtotal, 75.0)
        self.assertEqual(rental.vehicle_id.status, "cleaning")
        rental.action_create_invoice()
        self.assertEqual(rental.state, "invoiced")
        self.assertTrue(rental.invoice_id)
        self.assertEqual(rental.invoice_id.move_type, "out_invoice")
        self.assertEqual(rental.invoice_id.amount_untaxed, rental.amount_untaxed)
        with self.assertRaises(UserError):
            rental.action_create_invoice()

    def test_invoice_blocked_before_return(self):
        rental = self._make_rental()
        rental.action_confirm()
        with self.assertRaises(UserError):
            rental.action_create_invoice()

    def test_hold_expiry_cron(self):
        rental = self._make_rental()
        rental.hold_expiry = fields.Datetime.now() - timedelta(days=1)
        self.env["camper.rental"].cron_expire_holds()
        self.assertEqual(rental.state, "cancelled")

    def test_pickup_and_return_reminders(self):
        # Isolate from demo data.
        self.env["camper.rental"].search([
            ("pickup_reminder_sent", "=", False),
        ]).write({"pickup_reminder_sent": True})
        self.env["camper.rental"].search([
            ("return_reminder_sent", "=", False),
        ]).write({"return_reminder_sent": True})
        tomorrow = fields.Datetime.now().replace(
            hour=10, minute=0, second=0, microsecond=0) + timedelta(days=1)
        rental = self._make_rental(start=tomorrow)
        rental.action_confirm()
        mails_before = self.env["mail.mail"].search_count([])
        self.env["camper.rental"].cron_pickup_reminders()
        self.assertTrue(rental.pickup_reminder_sent)
        self.assertEqual(self.env["mail.mail"].search_count([]), mails_before + 1)

    def test_overdue_cron(self):
        self.env["camper.rental"].search([
            ("state", "=", "handed_over"),
            ("overdue_alert_sent", "=", False),
        ]).write({"overdue_alert_sent": True, "state": "returned"})
        rental = self._make_rental(start=fields.Datetime.now() - timedelta(days=10))
        rental.action_confirm()
        rental.deposit_received = True
        rental.mileage_out = 10000
        rental.action_handover()
        rental.date_return = fields.Datetime.now() - timedelta(days=2)
        self.env["camper.rental"].cron_overdue_alerts()
        self.assertTrue(rental.overdue_alert_sent)

    def test_dashboard(self):
        rental = self._make_rental()
        data = self.env["camper.rental"].get_dashboard_data()
        self.assertGreaterEqual(data["counts"]["draft"], 1)
        self.assertEqual(len(data["activity"]), 14)
        self.assertIn("fleet_total", data)

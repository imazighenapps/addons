# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEventVenueManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({
            "name": "Test Client", "email": "client@example.com",
            "customer_rank": 1,
        })
        cls.space = cls.env["venue.space"].create({
            "name": "Test Hall",
            "code": "TH",
            "capacity_banquet": 100,
            "capacity_theatre": 120,
            "capacity_cocktail": 140,
            "capacity_classroom": 60,
            "day_rate": 1000.0,
            "weekend_rate": 1500.0,
        })
        cls.other_space = cls.env["venue.space"].create({
            "name": "Test Garden",
            "capacity_banquet": 50,
            "day_rate": 500.0,
            "weekend_rate": 700.0,
        })
        cls.start = fields.Datetime.now().replace(
            hour=16, minute=0, second=0, microsecond=0) + timedelta(days=30)

    def _make_booking(self, spaces=None, start=None, **vals):
        start = start or self.start
        values = {
            "event_title": "Test Event",
            "event_type": "wedding",
            "customer_id": self.customer.id,
            "space_ids": [(6, 0, [(spaces or self.space).id])],
            "setup_from": start - timedelta(hours=8),
            "event_start": start,
            "event_end": start + timedelta(hours=7),
            "teardown_until": start + timedelta(hours=9),
            "setup_style": "banquet",
            "guest_expected": 80,
        }
        values.update(vals)
        return self.env["venue.booking"].create(values)

    def test_sequence_and_setup_counts(self):
        booking = self._make_booking()
        self.assertTrue(booking.name.startswith("VEN/"))
        self.assertEqual(booking.tables_needed, 10)  # 80 guests / 8
        self.assertEqual(booking.chairs_needed, 80)
        self.assertEqual(booking.capacity_total, 100)
        self.assertFalse(booking.is_over_capacity)
        self.assertEqual(booking.rental_fee, 1000.0)

    def test_weekend_rate(self):
        today = fields.Datetime.now()
        offset = (5 - today.weekday()) % 7
        start = today.replace(hour=16, minute=0, second=0,
                              microsecond=0) + timedelta(days=offset)
        booking = self._make_booking(start=start)
        self.assertIn(start.weekday(), (5, 6))
        self.assertEqual(booking.rental_fee, 1500.0)

    def test_overlap_guard_per_space(self):
        self._make_booking()
        with self.assertRaises(ValidationError):
            self._make_booking(start=self.start + timedelta(hours=3))
        # Same slot on another space is fine.
        other = self._make_booking(spaces=self.other_space)
        self.assertTrue(other.id)

    def test_confirm_generates_milestones(self):
        booking = self._make_booking()
        self.env["venue.booking.line"].create({
            "booking_id": booking.id,
            "line_type": "extra",
            "description": "Extra tables",
            "quantity": 2,
            "price_unit": 50.0,
        })
        booking.action_confirm()
        self.assertEqual(booking.state, "confirmed")
        self.assertFalse(booking.hold_expiry)
        self.assertEqual(len(booking.milestone_ids), 3)
        total = sum(booking.milestone_ids.mapped("amount"))
        self.assertAlmostEqual(total, booking.amount_total, places=2)

    def test_over_capacity_blocks_confirm(self):
        booking = self._make_booking(guest_expected=500)
        self.assertTrue(booking.is_over_capacity)
        with self.assertRaises(UserError):
            booking.action_confirm()

    def test_complete_gate_unpaid_milestones(self):
        booking = self._make_booking()
        booking.action_confirm()
        with self.assertRaises(UserError):
            booking.action_complete()
        booking.milestone_ids.write({"paid": True})
        booking.action_complete()
        self.assertEqual(booking.state, "completed")

    def test_invoice_after_complete(self):
        booking = self._make_booking()
        booking.action_confirm()
        booking.milestone_ids.write({"paid": True})
        with self.assertRaises(UserError):
            booking.action_create_invoice()
        booking.action_complete()
        booking.action_create_invoice()
        self.assertEqual(booking.state, "invoiced")
        self.assertTrue(booking.invoice_id)
        self.assertEqual(booking.invoice_id.amount_untaxed, booking.amount_untaxed)

    def test_hold_expiry_cron(self):
        booking = self._make_booking()
        booking.hold_expiry = fields.Datetime.now() - timedelta(days=1)
        self.env["venue.booking"].cron_expire_holds()
        self.assertEqual(booking.state, "cancelled")

    def test_milestone_reminder_cron(self):
        self.env["venue.milestone"].search([
            ("reminder_sent", "=", False),
        ]).write({"reminder_sent": True, "paid": True})
        booking = self._make_booking()
        booking.action_confirm()
        mails_before = self.env["mail.mail"].search_count([])
        self.env["venue.booking"].cron_milestone_reminders()
        horizon = fields.Date.context_today(
            self.env["venue.booking"]) + timedelta(days=7)
        due_soon = booking.milestone_ids.filtered(
            lambda m: not m.paid and m.due_date and m.due_date <= horizon)
        self.assertTrue(due_soon and all(m.reminder_sent for m in due_soon))
        self.assertGreater(self.env["mail.mail"].search_count([]), mails_before)

    def test_dashboard(self):
        self._make_booking()
        data = self.env["venue.booking"].get_dashboard_data()
        self.assertGreaterEqual(data["counts"]["draft"], 1)
        self.assertEqual(len(data["activity"]), 14)
        self.assertIn("spaces_total", data)

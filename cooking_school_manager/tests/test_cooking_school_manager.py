# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCookingSchoolManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({
            "name": "Test Participant", "email": "participant@example.com",
            "customer_rank": 1,
        })
        cls.course = cls.env["cooking.course"].create({
            "name": "Test Pasta Course",
            "level": "beginner",
            "price_per_person": 50.0,
            "min_participants": 2,
            "max_participants": 4,
        })

    def _make_session(self, seats_total=4, **vals):
        start = fields.Datetime.now().replace(
            hour=18, minute=0, second=0, microsecond=0) + timedelta(days=7)
        values = {
            "course_id": self.course.id,
            "chef_id": self.env.user.id,
            "date_start": start,
            "date_end": start + timedelta(hours=3),
            "seats_total": seats_total,
            "price_per_person": 50.0,
        }
        values.update(vals)
        return self.env["cooking.session"].create(values)

    def _register(self, session, seats=1, state="booked", **vals):
        values = {
            "session_id": session.id,
            "partner_id": self.customer.id,
            "participant_name": "Test Participant",
            "seats": seats,
            "price_per_person": 50.0,
            "state": state,
        }
        values.update(vals)
        return self.env["cooking.registration"].create(values)

    def test_session_name_and_fill(self):
        session = self._make_session()
        self.assertIn("Test Pasta Course", session.name)
        self._register(session, seats=3)
        self.assertEqual(session.seats_booked, 3)
        self.assertEqual(session.seats_remaining, 1)
        self.assertEqual(session.fill_rate, 75.0)

    def test_seat_capacity_guard(self):
        session = self._make_session(seats_total=2)
        self._register(session, seats=2)
        with self.assertRaises(ValidationError):
            self._register(session, seats=1)
        # Waiting-list registrations do not consume seats.
        waiting = self._register(session, seats=5, state="waitlist")
        self.assertEqual(waiting.state, "waitlist")

    def test_waitlist_promotion_on_cancellation(self):
        session = self._make_session(seats_total=2)
        first = self._register(session, seats=2)
        second = self._register(session, seats=1, state="waitlist",
                                participant_name="Second")
        third = self._register(session, seats=1, state="waitlist",
                               participant_name="Third")
        first.action_cancel()
        self.assertEqual(second.state, "booked")
        self.assertEqual(third.state, "booked")
        self.assertEqual(session.seats_booked, 2)

    def test_confirm_minimum_gate(self):
        session = self._make_session()
        with self.assertRaises(UserError):
            session.action_confirm()
        self._register(session, seats=2)
        session.action_confirm()
        self.assertEqual(session.state, "confirmed")

    def test_registration_total_and_invoice(self):
        session = self._make_session(seats_total=10)
        registration = self._register(session, seats=3)
        self.assertEqual(registration.total_amount, 150.0)
        registration.action_create_invoice()
        self.assertTrue(registration.invoice_id)
        self.assertEqual(registration.invoice_id.move_type, "out_invoice")
        self.assertEqual(registration.invoice_id.amount_untaxed, 150.0)
        with self.assertRaises(UserError):
            registration.action_create_invoice()

    def test_cancelled_registration_not_invoiced(self):
        session = self._make_session(seats_total=10)
        registration = self._register(session, seats=1)
        registration.action_cancel()
        with self.assertRaises(UserError):
            registration.action_create_invoice()

    def test_ingredient_totals(self):
        session = self._make_session(seats_total=10)
        self._register(session, seats=5)
        line = self.env["cooking.ingredient.line"].create({
            "session_id": session.id,
            "name": "Flour",
            "quantity_per_person": 100.0,
            "unit": "g",
            "unit_cost": 0.01,
        })
        self.assertEqual(line.total_quantity, 500.0)
        self.assertEqual(line.total_cost, 5.0)
        self.assertEqual(session.ingredient_cost, 5.0)

    def test_reminder_cron(self):
        self.env["cooking.session"].search([
            ("reminder_sent", "=", False),
        ]).write({"reminder_sent": True})
        tomorrow = fields.Datetime.now().replace(
            hour=18, minute=0, second=0, microsecond=0) + timedelta(days=1)
        session = self._make_session(date_start=tomorrow,
                                     date_end=tomorrow + timedelta(hours=3))
        self._register(session, seats=1)
        mails_before = self.env["mail.mail"].search_count([])
        self.env["cooking.session"].cron_session_reminders()
        self.assertTrue(session.reminder_sent)
        self.assertGreater(self.env["mail.mail"].search_count([]), mails_before)

    def test_promote_cron(self):
        session = self._make_session(seats_total=2)
        self._register(session, seats=2)
        waiting = self._register(session, seats=1, state="waitlist",
                                 participant_name="Waiting One")
        # Free a seat by cancelling through the model field, then let
        # the cron promote (cancellation via action would already promote).
        booked = session.registration_ids.filtered(
            lambda r: r.state == "booked")
        booked.write({"state": "cancelled"})
        self.env["cooking.session"].cron_promote_waitlists()
        self.assertEqual(waiting.state, "booked")

    def test_dashboard(self):
        self._make_session()
        data = self.env["cooking.session"].get_dashboard_data()
        self.assertGreaterEqual(data["counts"]["draft"], 1)
        self.assertEqual(len(data["activity"]), 14)
        self.assertIn("allergy_alerts", data)

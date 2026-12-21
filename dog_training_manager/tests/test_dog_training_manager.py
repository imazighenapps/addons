# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDogTrainingManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.owner = cls.env["res.partner"].create({
            "name": "Test Owner", "email": "owner@example.com",
            "customer_rank": 1,
        })
        cls.dog = cls.env["dog.dog"].create({
            "name": "Testdog",
            "breed": "Labrador",
            "owner_id": cls.owner.id,
            "level": "basic",
            "vaccination_expiry": fields.Date.context_today(
                cls.env["dog.dog"]) + timedelta(days=15),
        })
        cls.course = cls.env["dog.course"].create({
            "name": "Test Basic Course",
            "format": "group",
            "level": "basic",
            "price": 50.0,
            "min_dogs": 2,
            "max_dogs": 4,
        })
        cls.skill = cls.env["dog.skill"].create({
            "course_id": cls.course.id,
            "name": "Test Sit",
            "sequence": 10,
        })

    def _make_dog(self, name):
        return self.env["dog.dog"].create({
            "name": name,
            "owner_id": self.owner.id,
            "level": "basic",
        })

    def _make_session(self, seats_total=4, **vals):
        start = fields.Datetime.now().replace(
            hour=18, minute=0, second=0, microsecond=0) + timedelta(days=7)
        values = {
            "course_id": self.course.id,
            "trainer_id": self.env.user.id,
            "date_start": start,
            "date_end": start + timedelta(hours=1),
            "seats_total": seats_total,
            "price_per_dog": 50.0,
        }
        values.update(vals)
        return self.env["dog.session"].create(values)

    def _register(self, session, dog=None, state="booked"):
        return self.env["dog.registration"].create({
            "session_id": session.id,
            "dog_id": (dog or self.dog).id,
            "price_per_dog": 50.0,
            "state": state,
        })

    def test_session_name_and_fill(self):
        session = self._make_session()
        self.assertIn("Test Basic Course", session.name)
        self._register(session)
        self.assertEqual(session.seats_booked, 1)
        self.assertEqual(session.fill_rate, 25.0)

    def test_capacity_guard_and_duplicate(self):
        session = self._make_session(seats_total=1)
        self._register(session)
        other = self._make_dog("Otherdog")
        with self.assertRaises(ValidationError):
            self._register(session, dog=other)
        with self.assertRaises(ValidationError):
            self._register(session, dog=self.dog, state="waitlist")

    def test_waitlist_promotion_on_cancellation(self):
        session = self._make_session(seats_total=1)
        first = self._register(session)
        waiting = self._register(
            session, dog=self._make_dog("Waitingdog"), state="waitlist")
        first.action_cancel()
        self.assertEqual(waiting.state, "booked")

    def test_confirm_minimum_gate(self):
        session = self._make_session()
        with self.assertRaises(UserError):
            session.action_confirm()
        self._register(session)
        self._register(session, dog=self._make_dog("Seconddog"))
        session.action_confirm()
        self.assertEqual(session.state, "confirmed")

    def test_registration_invoice(self):
        session = self._make_session(seats_total=10)
        registration = self._register(session)
        registration.action_create_invoice()
        self.assertTrue(registration.invoice_id)
        self.assertEqual(registration.invoice_id.amount_untaxed, 50.0)
        cancelled = self._register(
            session, dog=self._make_dog("Canceldog"), state="waitlist")
        cancelled.action_cancel()
        with self.assertRaises(UserError):
            cancelled.action_create_invoice()

    def test_mastered_count_latest_wins(self):
        self.env["dog.assessment"].create({
            "dog_id": self.dog.id,
            "skill_id": self.skill.id,
            "date": fields.Date.context_today(self.env["dog.dog"]),
            "result": "mastered",
        })
        self.assertEqual(self.dog.mastered_count, 1)
        self.env["dog.assessment"].create({
            "dog_id": self.dog.id,
            "skill_id": self.skill.id,
            "date": fields.Date.context_today(
                self.env["dog.dog"]) + timedelta(days=1),
            "result": "learning",
        })
        self.assertEqual(self.dog.mastered_count, 0)

    def test_stay_total_overlap_and_invoice_gate(self):
        course = self.env["dog.course"].create({
            "name": "Test Board Train",
            "format": "board_train",
            "price": 60.0,
            "min_dogs": 1,
            "max_dogs": 1,
        })
        today = fields.Date.context_today(self.env["dog.stay"])
        stay = self.env["dog.stay"].create({
            "dog_id": self.dog.id,
            "course_id": course.id,
            "trainer_id": self.env.user.id,
            "date_start": today,
            "date_end": today + timedelta(days=14),
            "price_per_day": 60.0,
        })
        self.assertEqual(stay.days_count, 14)
        self.assertEqual(stay.total_amount, 840.0)
        with self.assertRaises(ValidationError):
            self.env["dog.stay"].create({
                "dog_id": self.dog.id,
                "course_id": course.id,
                "trainer_id": self.env.user.id,
                "date_start": today + timedelta(days=5),
                "date_end": today + timedelta(days=10),
                "price_per_day": 60.0,
            })
        with self.assertRaises(UserError):
            stay.action_create_invoice()
        stay.action_complete()
        stay.action_create_invoice()
        self.assertTrue(stay.invoice_id)
        self.assertEqual(stay.invoice_id.amount_untaxed, 840.0)

    def test_vaccination_reminder_cron(self):
        self.env["dog.dog"].search([
            ("vaccination_reminder_for", "!=", False),
        ]).write({"vaccination_reminder_for": False})
        dog = self._make_dog("Vaccdog")
        dog.vaccination_expiry = fields.Date.context_today(
            self.env["dog.dog"]) + timedelta(days=10)
        self.env["dog.dog"].cron_vaccination_reminders()
        self.assertEqual(dog.vaccination_reminder_for, dog.vaccination_expiry)

    def test_session_reminder_cron(self):
        self.env["dog.session"].search([
            ("reminder_sent", "=", False),
        ]).write({"reminder_sent": True})
        tomorrow = fields.Datetime.now().replace(
            hour=18, minute=0, second=0, microsecond=0) + timedelta(days=1)
        session = self._make_session(date_start=tomorrow,
                                     date_end=tomorrow + timedelta(hours=1))
        self._register(session)
        mails_before = self.env["mail.mail"].search_count([])
        self.env["dog.session"].cron_session_reminders()
        self.assertTrue(session.reminder_sent)
        self.assertGreater(self.env["mail.mail"].search_count([]), mails_before)

    def test_dashboard(self):
        self._make_session()
        data = self.env["dog.session"].get_dashboard_data()
        self.assertGreaterEqual(data["counts"]["draft"], 1)
        self.assertEqual(len(data["activity"]), 14)
        self.assertIn("current_stays", data)

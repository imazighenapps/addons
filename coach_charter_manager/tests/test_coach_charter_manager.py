# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCoachCharterManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({
            "name": "Test Customer", "email": "customer@example.com",
            "customer_rank": 1,
        })
        cls.vehicle = cls.env["charter.vehicle"].create({
            "plate": "TEST 001",
            "make": "Test",
            "model": "Coach",
            "year": 2022,
            "seats": 50,
            "mileage": 10000,
            "rate_per_km": 1.0,
            "rate_per_hour": 40.0,
        })
        cls.vehicle2 = cls.env["charter.vehicle"].create({
            "plate": "TEST 002",
            "make": "Test",
            "model": "Minibus",
            "vehicle_type": "minibus",
            "seats": 19,
            "mileage": 5000,
            "rate_per_km": 0.8,
            "rate_per_hour": 30.0,
        })
        driver_partner = cls.env["res.partner"].create({
            "name": "Test Driver", "email": "driver@example.com",
        })
        cls.driver = cls.env["charter.driver"].create({
            "partner_id": driver_partner.id,
            "licence_number": "LIC-1",
            "licence_category": "d",
            "licence_expiry": fields.Date.context_today(
                cls.env["charter.driver"]) + timedelta(days=365),
        })
        cls.start = fields.Datetime.now().replace(
            hour=8, minute=0, second=0, microsecond=0) + timedelta(days=14)

    def _make_trip(self, vehicle=None, start=None, hours=10, **vals):
        start = start or self.start
        values = {
            "trip_title": "Test Trip",
            "customer_id": self.customer.id,
            "vehicle_id": (vehicle or self.vehicle).id,
            "driver_id": self.driver.id,
            "pickup_address": "Pickup street 1",
            "dropoff_address": "Dropoff street 2",
            "date_start": start,
            "date_end": start + timedelta(hours=hours),
            "passengers": 20,
            "estimated_km": 100,
            "rate_per_km": 1.0,
            "rate_per_hour": 40.0,
        }
        values.update(vals)
        return self.env["charter.trip"].create(values)

    def test_sequence_and_estimate(self):
        trip = self._make_trip()
        self.assertTrue(trip.name.startswith("COACH/"))
        self.assertEqual(trip.estimated_hours, 10.0)
        # 100 km x 1.0 + 10 h x 40 = 500
        self.assertEqual(trip.amount_total, 500.0)

    def test_vehicle_and_driver_overlap_guards(self):
        self._make_trip()
        with self.assertRaises(ValidationError):
            self._make_trip(start=self.start + timedelta(hours=3))
        # Same driver, other vehicle, overlapping -> also blocked.
        with self.assertRaises(ValidationError):
            self._make_trip(vehicle=self.vehicle2,
                            start=self.start + timedelta(hours=3),
                            passengers=10)
        # A later trip with the same driver is fine.
        later = self._make_trip(start=self.start + timedelta(days=2))
        self.assertTrue(later.id)

    def test_passenger_capacity_guard(self):
        with self.assertRaises(ValidationError):
            self._make_trip(passengers=99)

    def test_confirm_gates(self):
        trip = self._make_trip(deposit_amount=200.0)
        with self.assertRaises(UserError):
            trip.action_confirm()  # deposit not received
        trip.deposit_received = True
        trip.action_confirm()
        self.assertEqual(trip.state, "confirmed")

    def test_expired_licence_blocks_confirm(self):
        expired_partner = self.env["res.partner"].create({
            "name": "Expired Driver",
        })
        expired = self.env["charter.driver"].create({
            "partner_id": expired_partner.id,
            "licence_number": "LIC-OLD",
            "licence_category": "d",
            "licence_expiry": fields.Date.context_today(
                self.env["charter.driver"]) - timedelta(days=1),
        })
        trip = self._make_trip(driver_id=expired.id)
        with self.assertRaises(UserError):
            trip.action_confirm()

    def test_trip_to_invoice_actuals(self):
        trip = self._make_trip()
        trip.action_confirm()
        trip.mileage_out = 10000
        trip.action_start_trip()
        self.assertEqual(trip.vehicle_id.status, "on_trip")
        trip.mileage_in = 10130
        with self.assertRaises(UserError):
            trip.action_complete()  # actual hours missing
        trip.actual_hours = 12.0
        self.env["charter.trip.line"].create({
            "trip_id": trip.id,
            "line_type": "toll_parking",
            "description": "Tolls and parking",
            "quantity": 1,
            "price_unit": 25.0,
        })
        trip.action_complete()
        self.assertEqual(trip.actual_km, 130)
        self.assertEqual(trip.vehicle_id.status, "available")
        # 130 km x 1.0 + 12 h x 40 + 25 = 635
        trip.action_create_invoice()
        self.assertEqual(trip.state, "invoiced")
        self.assertTrue(trip.invoice_id)
        self.assertEqual(trip.invoice_id.amount_untaxed, 635.0)
        with self.assertRaises(UserError):
            trip.action_create_invoice()

    def test_invoice_blocked_before_completion(self):
        trip = self._make_trip()
        trip.action_confirm()
        with self.assertRaises(UserError):
            trip.action_create_invoice()

    def test_quote_followup_cron(self):
        # Isolate from demo quotes.
        self.env["charter.trip"].search([
            ("state", "=", "draft"),
            ("quote_reminder_sent", "=", False),
        ]).write({"quote_reminder_sent": True})
        trip = self._make_trip(driver_id=False)
        self.env.cr.execute(
            "UPDATE charter_trip SET create_date = %s WHERE id = %s",
            (fields.Datetime.now() - timedelta(days=5), trip.id))
        trip.invalidate_recordset()
        mails_before = self.env["mail.mail"].search_count([])
        self.env["charter.trip"].cron_quote_followups()
        self.assertTrue(trip.quote_reminder_sent)
        self.assertGreater(self.env["mail.mail"].search_count([]), mails_before)

    def test_dashboard(self):
        self._make_trip()
        data = self.env["charter.trip"].get_dashboard_data()
        self.assertGreaterEqual(data["counts"]["draft"], 1)
        self.assertEqual(len(data["activity"]), 14)
        self.assertIn("fleet_total", data)

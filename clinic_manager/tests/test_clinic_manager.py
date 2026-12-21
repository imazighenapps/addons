# -*- coding: utf-8 -*-
from datetime import datetime, timedelta

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestClinicManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        insured = cls.env["res.partner"].create({
            "name": "Demo Insurance", "is_company": True,
        })
        cls.patient = cls.env["clinic.patient"].create({
            "partner_id": cls.env["res.partner"].create({
                "name": "Clinic Test Patient",
                "email": "patient@example.com",
            }).id,
            "birth_date": "1990-05-17",
            "allergies": "Penicillin",
            "insurance_partner_id": insured.id,
            "insurance_rate": 70.0,
        })
        cls.doctor = cls.env["res.users"].create({
            "name": "Dr Test",
            "login": "dr.test.clinic",
            "clinic_specialty": "General Medicine",
            "consultation_fee": 50.0,
        })

    def _appointment(self, start, hours=1):
        return self.env["clinic.appointment"].create({
            "patient_id": self.patient.id,
            "doctor_id": self.doctor.id,
            "date_start": start,
            "date_end": start + timedelta(hours=hours),
            "fee_amount": 50.0,
        })

    def test_patient_age(self):
        self.assertTrue(30 <= self.patient.age <= 40)

    def test_overlap_rejected(self):
        start = datetime.now().replace(minute=0, second=0, microsecond=0) \
            + timedelta(days=2)
        self._appointment(start)
        with self.assertRaises(ValidationError):
            self._appointment(start + timedelta(minutes=30))

    def test_dashboard_data_structure(self):
        data = self.env["clinic.appointment"].get_dashboard_data()
        self.assertIn("stats", data)
        self.assertIn("today_count", data["stats"])
        self.assertIn("today", data)
        self.assertIn("waiting", data)
        self.assertEqual(len(data["revenue_week"]), 7)
        self.assertIn("per_doctor", data)
        self.assertIn("followups_due", data)
        self.assertIn("pending_exams", data)
        self.assertIn("low_stock", data)

    def test_consultation_invoice_split(self):
        journal = self.env["account.journal"].search(
            [("type", "=", "sale")], limit=1)
        if not journal:
            self.skipTest("no sales journal in test DB")
        start = datetime.now().replace(minute=0, second=0, microsecond=0) \
            + timedelta(days=3)
        appointment = self._appointment(start)
        appointment.action_start_consultation()
        consultation = appointment.consultation_ids[0]
        consultation.payment_mode = "split"
        consultation.action_create_invoices()
        self.assertTrue(consultation.insurance_invoice_id)
        self.assertTrue(consultation.invoice_id)
        # 50 fee, 70% insurance -> 35 / 15
        self.assertAlmostEqual(
            consultation.insurance_invoice_id.amount_total, 35.0, places=2)
        self.assertAlmostEqual(
            consultation.invoice_id.amount_total, 15.0, places=2)

    def test_book_followup(self):
        consultation = self.env["clinic.consultation"].create({
            "patient_id": self.patient.id,
            "doctor_id": self.doctor.id,
            "date": "2026-01-10",
            "status": "done",
            "follow_up_date": "2026-02-01",
            "fee_amount": 50.0,
        })
        appt_id = consultation.action_book_followup()
        appointment = self.env["clinic.appointment"].browse(appt_id)
        self.assertTrue(appointment.exists())
        self.assertEqual(appointment.patient_id, self.patient)
        self.assertEqual(appointment.appointment_type, "follow_up")

    def test_vaccination_reminder_stamps(self):
        from datetime import date, timedelta
        partner = self.env["res.partner"].create({
            "name": "Vacc Reminder Patient", "email": "vacc@example.com",
        })
        patient = self.env["clinic.patient"].create({
            "partner_id": partner.id,
        })
        vaccination = self.env["clinic.vaccination"].create({
            "patient_id": patient.id,
            "vaccine_name": "Influenza",
            "date": "2026-01-01",
            "next_due_date": (date.today() + timedelta(days=5)).isoformat(),
        })
        self.env["clinic.vaccination"].action_send_vaccination_reminders()
        self.assertEqual(vaccination.reminder_sent_date, date.today())

    def test_check_in_assigns_ticket_and_waiting_room_data(self):
        start = datetime.now().replace(minute=0, second=0, microsecond=0) \
            + timedelta(days=1)
        appointment = self._appointment(start)
        appointment.action_check_in()
        self.assertTrue(appointment.ticket_number)
        self.assertTrue(appointment.ticket_number.startswith("T-"))
        data = self.env["clinic.appointment"].get_waiting_room_data()
        self.assertIn("now_serving", data)
        self.assertIn("waiting", data)
        self.assertIn("date", data)

    def test_certificate_end_date(self):
        consultation = self.env["clinic.consultation"].create({
            "patient_id": self.patient.id,
            "doctor_id": self.doctor.id,
            "date": "2026-01-10",
            "certificate_start": "2026-01-10",
            "certificate_days": 3,
        })
        self.assertEqual(
            consultation.certificate_end_date.isoformat(), "2026-01-12")

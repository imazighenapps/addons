# -*- coding: utf-8 -*-
from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResUsers(models.Model):
    _inherit = "res.users"

    clinic_specialty = fields.Char(string="Medical Specialty")
    clinic_currency_id = fields.Many2one(
        related="company_id.currency_id", readonly=True,
        string="Consultation Currency")
    consultation_fee = fields.Monetary(
        string="Consultation Fee",
        currency_field="clinic_currency_id")


class ProductTemplate(models.Model):
    _inherit = "product.template"

    clinic_min_stock = fields.Float(
        string="Minimum Stock Alert", default=0.0,
        help="Alert in the clinic dashboard when the available quantity "
             "falls below this threshold.")


class ClinicPatient(models.Model):
    _name = "clinic.patient"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Clinic Patient"
    _order = "name"

    name = fields.Char(
        related="partner_id.name", store=True, readonly=True)
    partner_id = fields.Many2one(
        "res.partner", string="Patient (Contact)", required=True,
        ondelete="restrict")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    birth_date = fields.Date(string="Birth Date")
    age = fields.Integer(
        string="Age (years)", compute="_compute_age")
    gender = fields.Selection(
        [("male", "Male"), ("female", "Female"), ("other", "Other")])
    blood_type = fields.Selection(
        [("A+", "A+"), ("A-", "A-"), ("B+", "B+"), ("B-", "B-"),
         ("AB+", "AB+"), ("AB-", "AB-"), ("O+", "O+"), ("O-", "O-")],
        string="Blood Type")
    allergies = fields.Text(
        string="Allergies (alert)",
        help="Allergies and contraindications — always check before prescribing.")
    chronic_conditions = fields.Text(string="Chronic Conditions")
    current_medications = fields.Text(
        string="Current Medications",
        help="Long-term treatments currently taken by the patient.")
    data_consent = fields.Boolean(
        string="Data Processing Consent", default=False)
    consent_date = fields.Date(string="Consent Date")
    emergency_contact = fields.Char(string="Emergency Contact")
    emergency_phone = fields.Char(string="Emergency Phone")
    insurance_name = fields.Char(string="Insurance / Mutuelle")
    insurance_partner_id = fields.Many2one(
        "res.partner", string="Insurance Partner")
    insurance_rate = fields.Float(
        string="Insurance Coverage (%)", default=0.0,
        help="Percentage of fees covered by the insurance/mutuelle.")
    appointment_ids = fields.One2many(
        "clinic.appointment", "patient_id", string="Appointments")
    consultation_ids = fields.One2many(
        "clinic.consultation", "patient_id", string="Consultations")
    vaccination_ids = fields.One2many(
        "clinic.vaccination", "patient_id", string="Vaccinations")
    appointment_count = fields.Integer(
        string="Appointments Count", compute="_compute_counts")
    consultation_count = fields.Integer(
        string="Consultations Count", compute="_compute_counts")
    last_visit_date = fields.Date(
        string="Last Visit", compute="_compute_counts")
    notes = fields.Text()

    @api.depends("birth_date")
    def _compute_age(self):
        today = date.today()
        for patient in self:
            if patient.birth_date:
                born = patient.birth_date
                patient.age = today.year - born.year - (
                    (today.month, today.day) < (born.month, born.day))
            else:
                patient.age = False

    @api.depends("appointment_ids", "consultation_ids.date")
    def _compute_counts(self):
        for patient in self:
            patient.appointment_count = len(patient.appointment_ids)
            patient.consultation_count = len(patient.consultation_ids)
            done = patient.consultation_ids.filtered(lambda c: c.date)
            patient.last_visit_date = max(done.mapped("date")) if done else False

    @api.constrains("insurance_rate")
    def _check_insurance_rate(self):
        for patient in self:
            if patient.insurance_rate < 0 or patient.insurance_rate > 100:
                raise ValidationError(
                    _("Insurance coverage must be between 0 and 100%."))


class ClinicVaccination(models.Model):
    _name = "clinic.vaccination"
    _description = "Patient Vaccination"
    _order = "date desc, id desc"

    patient_id = fields.Many2one(
        "clinic.patient", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="patient_id.company_id", store=True, readonly=True)
    vaccine_name = fields.Char(required=True, string="Vaccine")
    date = fields.Date(required=True, default=fields.Date.context_today)
    dose = fields.Char(string="Dose")
    batch_number = fields.Char(string="Batch Number")
    next_due_date = fields.Date(string="Next Due Date")
    administering_doctor = fields.Char(string="Administered By")
    reminder_sent_date = fields.Date(
        string="Reminder Sent", readonly=True, copy=False)
    notes = fields.Text()

    @api.model
    def action_send_vaccination_reminders(self):
        today = fields.Date.context_today(self)
        vaccinations = self.search([
            ("next_due_date", "!=", False),
            ("next_due_date", ">=", today),
            ("next_due_date", "<=", today + timedelta(days=30)),
            ("reminder_sent_date", "!=", today),
        ])
        for vaccination in vaccinations:
            partner = vaccination.patient_id.partner_id
            if not partner or not partner.email:
                continue
            self.env["mail.mail"].create({
                "subject": _("Vaccination reminder: %s on %s")
                % (vaccination.vaccine_name, vaccination.next_due_date),
                "email_to": partner.email,
                "body_html": _(
                    "<p>Dear %s,</p><p>Your vaccination %s is due on %s. "
                    "Please contact us to schedule it.</p>"
                ) % (
                    partner.display_name,
                    vaccination.vaccine_name,
                    vaccination.next_due_date,
                ),
                "auto_delete": True,
            })
            vaccination.reminder_sent_date = today
        return True


class ClinicAppointment(models.Model):
    _name = "clinic.appointment"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Clinic Appointment"
    _order = "date_start"

    name = fields.Char(
        compute="_compute_name", store=True)
    patient_id = fields.Many2one(
        "clinic.patient", string="Patient", required=True,
        ondelete="cascade")
    partner_id = fields.Many2one(
        related="patient_id.partner_id", store=True, readonly=True)
    doctor_id = fields.Many2one(
        "res.users", string="Doctor", required=True,
        default=lambda self: self.env.user,
        domain="[('share', '=', False)]")
    company_id = fields.Many2one(
        related="patient_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    date_start = fields.Datetime(
        required=True,
        default=lambda self: fields.Datetime.now() + timedelta(hours=1))
    date_end = fields.Datetime(required=True)
    duration_hours = fields.Float(
        string="Duration (hours)", compute="_compute_duration", store=True)
    appointment_type = fields.Selection(
        [("consultation", "Consultation"), ("follow_up", "Follow-up"),
         ("control", "Control Visit"), ("exam", "Exam"),
         ("other", "Other")],
        string="Type", default="consultation", required=True)
    reason = fields.Char(string="Reason for Visit")
    is_teleconsultation = fields.Boolean(string="Teleconsultation")
    teleconsultation_link = fields.Char(string="Teleconsultation Link")
    weight_kg = fields.Float(string="Weight (kg)")
    height_cm = fields.Float(string="Height (cm)")
    bmi = fields.Float(string="BMI", compute="_compute_bmi")
    temperature_c = fields.Float(string="Temperature (°C)")
    bp_systolic = fields.Integer(string="Blood Pressure Systolic (mmHg)")
    bp_diastolic = fields.Integer(string="Blood Pressure Diastolic (mmHg)")
    heart_rate = fields.Integer(string="Heart Rate (bpm)")
    spo2 = fields.Float(string="SpO2 (%)")
    fee_amount = fields.Monetary(
        string="Consultation Fee", currency_field="currency_id", default=0.0)
    status = fields.Selection(
        [("scheduled", "Scheduled"), ("arrived", "Arrived"),
         ("in_consultation", "In Consultation"), ("done", "Done"),
         ("cancelled", "Cancelled"), ("no_show", "No Show")],
        default="scheduled", required=True, tracking=True)
    consultation_ids = fields.One2many(
        "clinic.consultation", "appointment_id", string="Consultations")
    reminder_sent = fields.Boolean(default=False, copy=False)
    ticket_number = fields.Char(
        string="Ticket Number", readonly=True, copy=False,
        help="Daily queue number assigned at check-in, shown on the "
             "waiting room display.")
    notes = fields.Text()

    @api.depends("patient_id.name", "date_start")
    def _compute_name(self):
        for appointment in self:
            label = appointment.patient_id.name or _("Patient")
            if appointment.date_start:
                label = "%s - %s" % (
                    label, appointment.date_start.strftime("%Y-%m-%d %H:%M"))
            appointment.name = label

    @api.depends("weight_kg", "height_cm")
    def _compute_bmi(self):
        for appointment in self:
            if appointment.weight_kg and appointment.height_cm:
                height_m = appointment.height_cm / 100.0
                appointment.bmi = appointment.weight_kg / (height_m * height_m)
            else:
                appointment.bmi = False

    @api.depends("date_start", "date_end")
    def _compute_duration(self):
        for appointment in self:
            if appointment.date_start and appointment.date_end:
                delta = appointment.date_end - appointment.date_start
                appointment.duration_hours = delta.total_seconds() / 3600.0
            else:
                appointment.duration_hours = 0.0

    @api.onchange("doctor_id")
    def _onchange_doctor_fee(self):
        for appointment in self:
            if appointment.doctor_id and appointment.doctor_id.consultation_fee:
                appointment.fee_amount = appointment.doctor_id.consultation_fee

    @api.constrains("date_start", "date_end", "doctor_id", "status")
    def _check_doctor_overlap(self):
        for appointment in self:
            if not (appointment.doctor_id and appointment.date_start
                    and appointment.date_end):
                continue
            if appointment.status in ("cancelled", "no_show"):
                continue
            if appointment.date_end <= appointment.date_start:
                raise ValidationError(
                    _("End date must be after start date."))
            others = self.search([
                ("doctor_id", "=", appointment.doctor_id.id),
                ("id", "!=", appointment.id),
                ("status", "not in", ["cancelled", "no_show"]),
                ("date_start", "<", appointment.date_end),
                ("date_end", ">", appointment.date_start),
            ])
            if others:
                raise ValidationError(
                    _("Doctor %s already has an appointment '%s' overlapping "
                      "this time slot.")
                    % (appointment.doctor_id.name, others[0].name))

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        day_start = fields.Datetime.to_string(today)
        day_end = fields.Datetime.to_string(today + timedelta(days=1))
        todays = self.search([
            ("date_start", ">=", day_start),
            ("date_start", "<", day_end),
            ("status", "!=", "cancelled"),
        ], order="date_start")
        waiting = todays.filtered(
            lambda a: a.status in ("arrived", "in_consultation"))
        invoices_today = self.env["account.move"].search([
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("invoice_date", "=", today),
        ])
        next_week = self.search_count([
            ("date_start", ">=", day_start),
            ("date_start", "<", fields.Datetime.to_string(today + timedelta(days=8))),
            ("status", "in", ["scheduled", "arrived"]),
        ])

        def fmt(appt):
            return {
                "id": appt.id,
                "time": appt.date_start.strftime("%H:%M") if appt.date_start else "",
                "patient": appt.patient_id.name or "",
                "doctor": appt.doctor_id.name or "",
                "status": appt.status,
                "reason": appt.reason or "",
                "allergies": bool(appt.patient_id.allergies),
            }

        revenue_week = []
        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            day_invoices = self.env["account.move"].search([
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("invoice_date", "=", day),
            ])
            revenue_week.append({
                "date": day.isoformat(),
                "label": day.strftime("%d/%m"),
                "amount": sum(day_invoices.mapped("amount_total")),
            })
        per_doctor_map = {}
        for appt in todays:
            key = appt.doctor_id.id or 0
            entry = per_doctor_map.setdefault(key, {
                "doctor": appt.doctor_id.name or "",
                "count": 0, "done": 0,
            })
            entry["count"] += 1
            if appt.status == "done":
                entry["done"] += 1
        per_doctor = sorted(per_doctor_map.values(), key=lambda d: -d["count"])
        followups = self.env["clinic.consultation"].search([
            ("status", "=", "done"),
            ("follow_up_date", "!=", False),
            ("follow_up_date", "<=", today + timedelta(days=7)),
        ], order="follow_up_date", limit=10)
        pending_exams = self.env["clinic.exam"].search([
            ("status", "=", "requested"),
            ("requested_date", "<=", today - timedelta(days=7)),
        ], order="requested_date", limit=10)
        vacc_due = self.env["clinic.vaccination"].search([
            ("next_due_date", "!=", False),
            ("next_due_date", "<=", today + timedelta(days=30)),
        ], order="next_due_date", limit=10)
        low_stock_templates = [
            t for t in self.env["product.template"].search(
                [("clinic_min_stock", ">", 0)])
            if t.qty_available < t.clinic_min_stock
        ]
        no_show_month = self.search_count([
            ("status", "=", "no_show"),
            ("date_start", ">=", fields.Datetime.to_string(
                today.replace(day=1))),
            ("date_start", "<", fields.Datetime.to_string(
                today + timedelta(days=1))),
        ])

        return {
            "date": today.isoformat(),
            "stats": {
                "today_count": len(todays),
                "waiting_count": len(waiting),
                "completed_today": len(todays.filtered(
                    lambda a: a.status == "done")),
                "next_7_days": next_week,
                "revenue_today": sum(invoices_today.mapped("amount_total")),
                "patients_total": self.env["clinic.patient"].search_count([]),
                "vaccinations_due": self.env["clinic.vaccination"].search_count([
                    ("next_due_date", "!=", False),
                    ("next_due_date", "<=",
                     fields.Date.to_string(today + timedelta(days=30))),
                ]),
                "no_show_month": no_show_month,
                "low_stock_count": len(low_stock_templates),
            },
            "today": [fmt(a) for a in todays],
            "waiting": [fmt(a) for a in waiting],
            "revenue_week": revenue_week,
            "per_doctor": per_doctor,
            "followups_due": [{
                "id": c.id,
                "patient": c.patient_id.name or "",
                "doctor": c.doctor_id.name or "",
                "date": c.follow_up_date.isoformat() if c.follow_up_date else "",
            } for c in followups],
            "pending_exams": [{
                "id": e.id,
                "patient": e.patient_id.name or "",
                "label": e.label or "",
                "days": (today - e.requested_date).days if e.requested_date else 0,
            } for e in pending_exams],
            "vaccinations_due_list": [{
                "id": v.id,
                "patient_id": v.patient_id.id,
                "patient": v.patient_id.name or "",
                "vaccine": v.vaccine_name or "",
                "due": v.next_due_date.isoformat() if v.next_due_date else "",
            } for v in vacc_due],
            "low_stock": [{
                "id": t.id,
                "name": t.name or "",
                "qty": t.qty_available,
                "min": t.clinic_min_stock,
            } for t in low_stock_templates[:10]],
        }

    def _ensure_ticket(self):
        """Assign the next waiting-room ticket of the day when missing."""
        today = fields.Date.context_today(self)
        day_start = fields.Datetime.to_string(today)
        day_end = fields.Datetime.to_string(today + timedelta(days=1))
        for appointment in self:
            if appointment.ticket_number:
                continue
            count = self.search_count([
                ("company_id", "=", appointment.company_id.id),
                ("date_start", ">=", day_start),
                ("date_start", "<", day_end),
                ("ticket_number", "!=", False),
            ])
            appointment.ticket_number = "T-%02d" % (count + 1)
        return True

    def action_check_in(self):
        self._ensure_ticket()
        for appointment in self:
            appointment.status = "arrived"
        return True

    @api.model
    def get_waiting_room_data(self):
        today = fields.Date.context_today(self)
        day_start = fields.Datetime.to_string(today)
        day_end = fields.Datetime.to_string(today + timedelta(days=1))

        def short_name(patient):
            full = (patient.name or "").strip()
            if not full:
                return ""
            parts = full.split()
            if len(parts) == 1:
                return parts[0]
            return "%s %s." % (parts[0], parts[-1][0].upper())

        def fmt(appt):
            return {
                "id": appt.id,
                "ticket": appt.ticket_number or "-",
                "patient": short_name(appt.patient_id),
                "doctor": appt.doctor_id.name or "",
                "time": appt.date_start.strftime("%H:%M") if appt.date_start else "",
                "status": appt.status,
            }

        in_consultation = self.search([
            ("company_id", "=", self.env.company.id),
            ("status", "=", "in_consultation"),
            ("date_start", ">=", day_start),
            ("date_start", "<", day_end),
        ], order="date_start", limit=1)
        waiting = self.search([
            ("company_id", "=", self.env.company.id),
            ("status", "=", "arrived"),
            ("date_start", ">=", day_start),
            ("date_start", "<", day_end),
        ], order="date_start")
        return {
            "date": today.isoformat(),
            "company": self.env.company.name or "",
            "now_serving": fmt(in_consultation) if in_consultation else False,
            "waiting": [fmt(a) for a in waiting],
        }

    def action_start_consultation(self):
        self._ensure_ticket()
        for appointment in self:
            appointment.status = "in_consultation"
            if not appointment.consultation_ids:
                self.env["clinic.consultation"].create({
                    "appointment_id": appointment.id,
                    "patient_id": appointment.patient_id.id,
                    "doctor_id": appointment.doctor_id.id,
                    "fee_amount": appointment.fee_amount,
                    "reason": appointment.reason or appointment.appointment_type,
                })
        return True

    def action_mark_done(self):
        for appointment in self:
            appointment.status = "done"
        return True

    def action_no_show(self):
        for appointment in self:
            appointment.status = "no_show"
        return True

    def action_cancel(self):
        for appointment in self:
            appointment.status = "cancelled"
        return True

    @api.model
    def action_send_appointment_reminders(self):
        tomorrow = fields.Date.context_today(self) + timedelta(days=1)
        appointments = self.search([
            ("status", "=", "scheduled"),
            ("reminder_sent", "=", False),
            ("date_start", ">=", fields.Datetime.to_string(tomorrow)),
            ("date_start", "<",
             fields.Datetime.to_string(tomorrow + timedelta(days=1))),
        ])
        for appointment in appointments:
            partner = appointment.patient_id.partner_id
            if not partner or not partner.email:
                continue
            self.env["mail.mail"].create({
                "subject": _("Appointment reminder - %s")
                % appointment.date_start,
                "email_to": partner.email,
                "body_html": _(
                    "<p>Dear %s,</p><p>Reminder: your appointment with "
                    "Dr %s is scheduled on %s.</p>"
                ) % (
                    partner.display_name,
                    appointment.doctor_id.name or "",
                    appointment.date_start,
                ),
                "auto_delete": True,
            })
            appointment.reminder_sent = True
        return True

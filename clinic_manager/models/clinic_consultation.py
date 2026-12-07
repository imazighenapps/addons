# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ClinicConsultation(models.Model):
    _name = "clinic.consultation"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Clinic Consultation"
    _order = "date desc, id desc"

    name = fields.Char(
        compute="_compute_name", store=True)
    appointment_id = fields.Many2one(
        "clinic.appointment", string="Appointment", ondelete="set null")
    patient_id = fields.Many2one(
        "clinic.patient", string="Patient", required=True,
        ondelete="cascade")
    patient_allergies = fields.Text(
        related="patient_id.allergies", string="Patient Allergies",
        readonly=True)
    doctor_id = fields.Many2one(
        "res.users", string="Doctor", required=True,
        default=lambda self: self.env.user,
        domain="[('share', '=', False)]")
    company_id = fields.Many2one(
        related="patient_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    reason = fields.Char(string="Reason for Visit")
    symptoms = fields.Text(string="Symptoms / History")
    examination = fields.Text(string="Clinical Examination")
    diagnosis = fields.Text(string="Diagnosis")
    treatment = fields.Text(string="Treatment Plan")
    follow_up_date = fields.Date(string="Follow-up Date")
    certificate_start = fields.Date(
        string="Medical Certificate From",
        help="First day of the work-stoppage certificate, if issued.")
    certificate_days = fields.Integer(
        string="Certificate Days", default=0,
        help="Number of days of the medical certificate (0 = none).")
    certificate_end_date = fields.Date(
        string="Certificate Until", compute="_compute_certificate_end",
        store=True)
    status = fields.Selection(
        [("draft", "Draft"), ("done", "Done"), ("cancelled", "Cancelled")],
        default="draft", required=True)
    fee_amount = fields.Monetary(
        string="Consultation Fee", currency_field="currency_id", default=0.0)
    act_ids = fields.One2many(
        "clinic.act.line", "consultation_id", string="Acts (Billing Lines)")
    acts_total = fields.Monetary(
        string="Acts Total", currency_field="currency_id",
        compute="_compute_acts_total", store=True)
    payment_mode = fields.Selection(
        [("patient", "Billed to Patient"), ("insurance", "Billed to Insurance"),
         ("split", "Split Patient / Insurance")],
        string="Billing Mode", default="patient")
    prescription_ids = fields.One2many(
        "clinic.prescription", "consultation_id", string="Prescriptions")
    exam_ids = fields.One2many(
        "clinic.exam", "consultation_id", string="Requested Exams")
    consumable_ids = fields.One2many(
        "clinic.consumable.line", "consultation_id",
        string="Consumed Products (Stock)")
    stock_applied = fields.Boolean(default=False, copy=False)
    invoice_id = fields.Many2one(
        "account.move", string="Patient Invoice", readonly=True, copy=False)
    insurance_invoice_id = fields.Many2one(
        "account.move", string="Insurance Invoice", readonly=True, copy=False)
    notes = fields.Text()

    @api.depends("patient_id.name", "date")
    def _compute_name(self):
        for consultation in self:
            label = consultation.patient_id.name or _("Patient")
            if consultation.date:
                label = "%s - %s" % (label, consultation.date)
            consultation.name = label

    @api.depends("certificate_start", "certificate_days")
    def _compute_certificate_end(self):
        from datetime import timedelta
        for consultation in self:
            if consultation.certificate_start and consultation.certificate_days:
                consultation.certificate_end_date = \
                    consultation.certificate_start + timedelta(
                        days=consultation.certificate_days - 1)
            else:
                consultation.certificate_end_date = False

    @api.depends("act_ids.amount")
    def _compute_acts_total(self):
        for consultation in self:
            consultation.acts_total = sum(consultation.act_ids.mapped("amount"))

    @api.onchange("appointment_id")
    def _onchange_appointment(self):
        for consultation in self:
            if consultation.appointment_id:
                consultation.patient_id = consultation.appointment_id.patient_id
                consultation.doctor_id = consultation.appointment_id.doctor_id
                consultation.reason = consultation.appointment_id.reason
                consultation.fee_amount = consultation.appointment_id.fee_amount

    def action_complete(self):
        for consultation in self:
            consultation.status = "done"
            if consultation.appointment_id:
                consultation.appointment_id.status = "done"
        return True

    def action_book_followup(self):
        self.ensure_one()
        target_date = self.follow_up_date or (
            fields.Date.context_today(self) + timedelta(days=1))
        start = datetime.combine(target_date, time(10, 0))
        appointment = self.env["clinic.appointment"].create({
            "patient_id": self.patient_id.id,
            "doctor_id": self.doctor_id.id,
            "date_start": start,
            "date_end": start + timedelta(minutes=30),
            "appointment_type": "follow_up",
            "reason": _("Follow-up consultation"),
            "fee_amount": self.fee_amount,
        })
        return appointment.id

    def action_cancel_consultation(self):
        for consultation in self:
            consultation.status = "cancelled"
        return True

    def _invoice_lines_for(self, total, label):
        if not self.act_ids:
            return [(label, total)]
        acts_total = self.acts_total or total or 1.0
        lines = []
        running = 0.0
        acts = self.act_ids.sorted(key=lambda a: (a.sequence, a.id))
        for index, act in enumerate(acts):
            if index == len(acts) - 1:
                amount = round(total - running, 2)
            else:
                amount = round(total * act.amount / acts_total, 2)
                running += amount
            if amount:
                name = "%s - %s" % (act.code, act.label) if act.code else act.label
                lines.append((name, amount))
        return lines or [(label, total)]

    def _create_invoice_for(self, partner, amount, label, lines_data=None):
        journal = self.env["account.journal"].search([
            ("type", "=", "sale"),
            ("company_id", "=", self.company_id.id),
        ], limit=1)
        if not journal:
            raise ValidationError(_("No sales journal found for this company."))
        if lines_data:
            invoice_lines = [(0, 0, {
                "name": name, "quantity": 1.0, "price_unit": round(value, 2),
            }) for name, value in lines_data if value]
        else:
            invoice_lines = [(0, 0, {
                "name": label, "quantity": 1.0, "price_unit": round(amount, 2),
            })]
        return self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": partner.id,
            "journal_id": journal.id,
            "company_id": self.company_id.id,
            "currency_id": self.currency_id.id,
            "invoice_date": self.date,
            "invoice_line_ids": invoice_lines,
            "ref": self.name,
        })

    def action_create_invoices(self):
        for consultation in self:
            if consultation.invoice_id or consultation.insurance_invoice_id:
                raise ValidationError(
                    _("Invoices have already been created for this consultation."))
            billable = consultation.acts_total if consultation.act_ids \
                else consultation.fee_amount
            if not billable:
                raise ValidationError(
                    _("Set a consultation fee or billing acts before creating invoices."))
            patient = consultation.patient_id
            label = _("Medical consultation - %s (%s)") % (
                patient.name, consultation.date)
            if consultation.payment_mode == "insurance":
                partner = patient.insurance_partner_id
                if not partner:
                    raise ValidationError(
                        _("Set an insurance partner on the patient file "
                          "for insurance billing."))
                move = consultation._create_invoice_for(
                    partner, billable, label,
                    consultation._invoice_lines_for(billable, label))
                consultation.insurance_invoice_id = move.id
            elif consultation.payment_mode == "split":
                partner_ins = patient.insurance_partner_id
                if not partner_ins:
                    raise ValidationError(
                        _("Set an insurance partner on the patient file "
                          "for split billing."))
                rate = patient.insurance_rate or 0.0
                ins_amount = billable * rate / 100.0
                pat_amount = billable - ins_amount
                if ins_amount:
                    consultation.insurance_invoice_id = \
                        consultation._create_invoice_for(
                            partner_ins, ins_amount, label,
                            consultation._invoice_lines_for(ins_amount, label)).id
                if pat_amount:
                    consultation.invoice_id = \
                        consultation._create_invoice_for(
                            patient.partner_id, pat_amount, label,
                            consultation._invoice_lines_for(pat_amount, label)).id
            else:
                consultation.invoice_id = consultation._create_invoice_for(
                    patient.partner_id, billable, label,
                    consultation._invoice_lines_for(billable, label)).id
        return True

    def action_apply_stock(self):
        for consultation in self:
            if consultation.stock_applied:
                raise ValidationError(
                    _("Consumed products have already been taken from stock."))
            moves = []
            for line in consultation.consumable_ids:
                if not line.product_id:
                    continue
                moves.append({
                    "product_id": line.product_id.id,
                    "name": consultation.name,
                    "product_uom_qty": line.quantity,
                    "location_id": line.source_location_id.id
                    if line.source_location_id else False,
                    "location_dest_id": line.dest_location_id.id
                    if line.dest_location_id else False,
                })
            usable = [m for m in moves if m["location_id"] and m["location_dest_id"]]
            if not usable:
                raise ValidationError(
                    _("Set source and consumption locations on the "
                      "consumed product lines before applying stock."))
            created = self.env["stock.move"].create(usable)
            created._action_confirm()
            created._action_assign()
            consultation.stock_applied = True
        return True


class ClinicPrescription(models.Model):
    _name = "clinic.prescription"
    _description = "Medical Prescription"
    _order = "date desc, id desc"

    name = fields.Char(
        compute="_compute_name", store=True)
    consultation_id = fields.Many2one(
        "clinic.consultation", required=True, ondelete="cascade")
    patient_id = fields.Many2one(
        related="consultation_id.patient_id", store=True, readonly=True)
    doctor_id = fields.Many2one(
        related="consultation_id.doctor_id", store=True, readonly=True)
    company_id = fields.Many2one(
        related="consultation_id.company_id", store=True, readonly=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    line_ids = fields.One2many(
        "clinic.prescription.line", "prescription_id", string="Medicines")
    notes = fields.Text()

    @api.depends("patient_id.name", "date")
    def _compute_name(self):
        for prescription in self:
            prescription.name = "%s - %s" % (
                prescription.patient_id.name or _("Patient"),
                prescription.date or "")


class ClinicPrescriptionLine(models.Model):
    _name = "clinic.prescription.line"
    _description = "Prescription Line"
    _order = "prescription_id, sequence, id"

    prescription_id = fields.Many2one(
        "clinic.prescription", required=True, ondelete="cascade")
    sequence = fields.Integer(default=10)
    medicine_name = fields.Char(string="Medicine", required=True)
    product_id = fields.Many2one(
        "product.product", string="Product (optional)")
    dosage = fields.Char(string="Dosage")
    frequency = fields.Char(string="Frequency")
    duration = fields.Char(string="Duration")
    instructions = fields.Text(string="Instructions")
    quantity = fields.Float(default=1.0)


class ClinicExam(models.Model):
    _name = "clinic.exam"
    _description = "Requested Medical Exam"
    _order = "requested_date desc, id desc"

    consultation_id = fields.Many2one(
        "clinic.consultation", required=True, ondelete="cascade")
    patient_id = fields.Many2one(
        related="consultation_id.patient_id", store=True, readonly=True)
    company_id = fields.Many2one(
        related="consultation_id.company_id", store=True, readonly=True)
    exam_type = fields.Selection(
        [("lab", "Laboratory"), ("imaging", "Imaging / Radiology"),
         ("other", "Other")],
        string="Exam Type", default="lab", required=True)
    label = fields.Char(required=True, string="Exam Label")
    requested_date = fields.Date(
        default=fields.Date.context_today, required=True)
    status = fields.Selection(
        [("requested", "Requested"), ("done", "Done"),
         ("cancelled", "Cancelled")],
        default="requested", required=True)
    result = fields.Text(string="Result")
    document_ids = fields.Many2many(
        "ir.attachment", string="Result Documents")
    notes = fields.Text()


class ClinicConsumableLine(models.Model):
    _name = "clinic.consumable.line"
    _description = "Consumed Product Line"
    _order = "consultation_id, id"

    consultation_id = fields.Many2one(
        "clinic.consultation", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="consultation_id.company_id", store=True, readonly=True)
    product_id = fields.Many2one(
        "product.product", string="Product", required=True)
    quantity = fields.Float(default=1.0, required=True)
    source_location_id = fields.Many2one(
        "stock.location", string="Source Location",
        domain="[('usage', '=', 'internal')]")
    dest_location_id = fields.Many2one(
        "stock.location", string="Consumption Location",
        domain="[('usage', '=', 'inventory')]")


class ClinicActLine(models.Model):
    _name = "clinic.act.line"
    _description = "Consultation Billing Act"
    _order = "consultation_id, sequence, id"

    consultation_id = fields.Many2one(
        "clinic.consultation", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="consultation_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="consultation_id.currency_id", store=True, readonly=True)
    sequence = fields.Integer(default=10)
    code = fields.Char(string="Act Code", help="Nomenclature code, e.g. consultation or imaging act code.")
    label = fields.Char(required=True, string="Act Label")
    amount = fields.Monetary(
        string="Amount", currency_field="currency_id", required=True, default=0.0)

# -*- coding: utf-8 -*-
from datetime import timedelta
from xml.sax.saxutils import escape as html_escape

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


STANDARD_CHECKLIST = [
    _("Administrative documents (DC1/DC2 or equivalent)"),
    _("Signed quotation schedule (DPGF)"),
    _("Price schedule / bill of quantities"),
    _("Technical memorandum"),
    _("Tax and social certificates"),
    _("Professional liability insurance certificate"),
    _("Decennial insurance certificate (if applicable)"),
    _("Submission slip / envelope labelling"),
]


class Tender(models.Model):
    _name = "tender.tender"
    _description = "Tender / Call for Tenders"
    _order = "submission_deadline, id"

    name = fields.Char(required=True, help="Subject of the contract.")
    reference = fields.Char(string="Tender Reference")
    contracting_authority = fields.Char(
        string="Contracting Authority",
        help="Public body or customer issuing the tender.")
    partner_id = fields.Many2one(
        "res.partner", string="Related Contact")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    estimated_amount = fields.Monetary(
        string="Estimated Amount", currency_field="currency_id")
    submission_deadline = fields.Datetime(required=True)
    question_deadline = fields.Datetime(string="Questions Deadline")
    opening_date = fields.Datetime(string="Bid Opening Date")
    status = fields.Selection(
        [("draft", "Draft"), ("open", "Open"), ("submitted", "Submitted"),
         ("won", "Won"), ("lost", "Lost"), ("cancelled", "Cancelled")],
        default="draft", required=True)
    submitted_date = fields.Datetime(string="Submitted On")
    last_reminder_date = fields.Date(
        string="Last Reminder Sent", readonly=True, copy=False)
    lost_reason = fields.Char(string="Lost Reason")
    days_left = fields.Integer(
        string="Days Left", compute="_compute_days_left",
        help="Days remaining before the submission deadline.")
    checklist_ids = fields.One2many(
        "tender.checklist.line", "tender_id", string="Submission Checklist")
    checklist_progress = fields.Float(
        string="Checklist Progress (%)", compute="_compute_progress")
    document_ids = fields.Many2many(
        "ir.attachment", string="Documents")
    notes = fields.Text()
    user_id = fields.Many2one(
        "res.users", string="Bid Manager",
        default=lambda self: self.env.user)

    @api.depends("submission_deadline")
    def _compute_days_left(self):
        today = fields.Date.context_today(self)
        for tender in self:
            if tender.submission_deadline:
                tender.days_left = (tender.submission_deadline.date() - today).days
            else:
                tender.days_left = False

    @api.depends("checklist_ids.done")
    def _compute_progress(self):
        for tender in self:
            total = len(tender.checklist_ids)
            done = len(tender.checklist_ids.filtered("done"))
            tender.checklist_progress = (100.0 * done / total) if total else 0.0

    @api.constrains("question_deadline", "opening_date", "submission_deadline")
    def _check_dates(self):
        for tender in self:
            if (tender.question_deadline and tender.submission_deadline
                    and tender.question_deadline > tender.submission_deadline):
                raise ValidationError(
                    _("Questions deadline must be before submission deadline."))

    def action_generate_checklist(self):
        for tender in self:
            if tender.checklist_ids:
                raise ValidationError(
                    _("A checklist already exists for this tender."))
            tender.checklist_ids = [
                (0, 0, {"name": item, "sequence": (i + 1) * 10})
                for i, item in enumerate(STANDARD_CHECKLIST)
            ]
        return True

    def action_open(self):
        for tender in self:
            tender.status = "open"
        return True

    def action_mark_submitted(self):
        for tender in self:
            if tender.status in ("won", "lost", "cancelled"):
                raise ValidationError(_("This tender can no longer be submitted."))
            tender.write({
                "status": "submitted",
                "submitted_date": fields.Datetime.now(),
            })
        return True

    def action_mark_won(self):
        for tender in self:
            tender.status = "won"
        return True

    def action_mark_lost(self):
        for tender in self:
            tender.status = "lost"
        return True

    def action_cancel(self):
        for tender in self:
            tender.status = "cancelled"
        return True

    @api.model
    def action_send_deadline_reminders(self):
        today = fields.Date.context_today(self)
        tenders = self.search([
            ("status", "=", "open"),
            ("submission_deadline", ">=", fields.Datetime.to_string(today)),
            ("submission_deadline", "<=",
             fields.Datetime.to_string(today + timedelta(days=7))),
        ])
        for tender in tenders:
            if tender.last_reminder_date == today:
                continue
            recipient = tender.user_id.partner_id
            if not recipient or not recipient.email:
                continue
            self.env["mail.mail"].create({
                "subject": _("Tender deadline in %s day(s): %s")
                % (tender.days_left, tender.name),
                "email_to": recipient.email,
                "body_html": _(
                    "<p>Reminder: the submission deadline for "
                    "<strong>%s</strong> (%s) is on %s "
                    "(%s day(s) left).</p>"
                    "<p>Checklist progress: %s%%.</p>"
                ) % (
                    html_escape(tender.name),
                    html_escape(tender.reference or "-"),
                    tender.submission_deadline,
                    tender.days_left,
                    round(tender.checklist_progress or 0.0),
                ),
                "auto_delete": True,
            })
            tender.last_reminder_date = today
        return True


class TenderChecklistLine(models.Model):
    _name = "tender.checklist.line"
    _description = "Tender Checklist Line"
    _order = "tender_id, sequence, id"

    tender_id = fields.Many2one(
        "tender.tender", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="tender_id.company_id", store=True, readonly=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    done = fields.Boolean(default=False)
    done_date = fields.Date(string="Done Date")

    @api.onchange("done")
    def _onchange_done(self):
        for line in self:
            line.done_date = fields.Date.context_today(self) if line.done else False

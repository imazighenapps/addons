# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DogStay(models.Model):
    _name = "dog.stay"
    _description = "Board & Train Stay"
    _order = "date_start desc, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(compute="_compute_name", store=True)
    dog_id = fields.Many2one(
        "dog.dog", string="Dog", required=True, tracking=True)
    owner_id = fields.Many2one(
        related="dog_id.owner_id", store=True, readonly=True, string="Owner")
    course_id = fields.Many2one(
        "dog.course", string="Program", required=True,
        domain="[('format', '=', 'board_train')]")
    trainer_id = fields.Many2one(
        "res.users", string="Trainer", required=True,
        default=lambda self: self.env.user,
        domain="[('share', '=', False)]")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    state = fields.Selection(
        [("ongoing", "Ongoing"), ("completed", "Completed"),
         ("cancelled", "Cancelled")],
        default="ongoing", required=True, tracking=True)

    date_start = fields.Date(
        string="Start date", required=True,
        default=fields.Date.context_today)
    date_end = fields.Date(
        string="End date", required=True,
        default=lambda self: fields.Date.context_today(self) + timedelta(days=14))
    days_count = fields.Integer(
        compute="_compute_days", store=True, string="Days")
    progress = fields.Float(
        string="Progress (%)", compute="_compute_progress")
    price_per_day = fields.Monetary(
        string="Price per day", currency_field="currency_id")
    total_amount = fields.Monetary(
        compute="_compute_days", store=True, string="Total",
        currency_field="currency_id")
    goals = fields.Text(
        string="Training goals",
        help="What the stay must achieve (recall, reactivity, walks...)")
    notes = fields.Text(string="Handover notes")

    report_line_ids = fields.One2many(
        "dog.stay.report", "stay_id", string="Daily reports")
    invoice_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False)
    invoice_count = fields.Integer(compute="_compute_invoice_count")
    end_reminder_sent = fields.Boolean(readonly=True, copy=False)
    # Release the vaccinated dog check helper used by cron on dog.dog.
    photo_ids = fields.Many2many(
        "ir.attachment", string="Stay photos",
        relation="dog_stay_photo_rel", column1="stay_id",
        column2="attachment_id")

    @api.depends("dog_id.name", "date_start")
    def _compute_name(self):
        for stay in self:
            label = stay.dog_id.name or _("Board & train")
            if stay.date_start:
                label = "%s - %s" % (label, stay.date_start)
            stay.name = label

    @api.depends("date_start", "date_end", "price_per_day")
    def _compute_days(self):
        for stay in self:
            if stay.date_start and stay.date_end:
                days = (stay.date_end - stay.date_start).days
                stay.days_count = max(0, days)
            else:
                stay.days_count = 0
            stay.total_amount = stay.days_count * (stay.price_per_day or 0.0)

    def _compute_progress(self):
        today = fields.Date.context_today(self)
        for stay in self:
            if stay.date_start and stay.date_end and stay.days_count:
                elapsed = (today - stay.date_start).days
                stay.progress = max(0.0, min(100.0,
                    100.0 * elapsed / stay.days_count))
            else:
                stay.progress = 0.0

    def _compute_invoice_count(self):
        for stay in self:
            stay.invoice_count = 1 if stay.invoice_id else 0

    @api.onchange("course_id")
    def _onchange_course(self):
        if self.course_id:
            self.price_per_day = self.course_id.price

    @api.constrains("dog_id", "date_start", "date_end", "state")
    def _check_overlap(self):
        for stay in self:
            if stay.state == "cancelled":
                continue
            if not (stay.dog_id and stay.date_start and stay.date_end):
                continue
            if stay.date_end <= stay.date_start:
                raise ValidationError(
                    _("The stay end date must be after its start date."))
            others = self.search([
                ("dog_id", "=", stay.dog_id.id),
                ("id", "!=", stay.id),
                ("state", "!=", "cancelled"),
                ("date_start", "<", stay.date_end),
                ("date_end", ">", stay.date_start),
            ])
            if others:
                raise ValidationError(
                    _("Dog %s already has a stay (%s) overlapping this period.")
                    % (stay.dog_id.name, others[0].name))

    def action_complete(self):
        for stay in self:
            if stay.state != "ongoing":
                raise UserError(_("Only an ongoing stay can be completed."))
            stay.state = "completed"
        return True

    def action_cancel(self):
        for stay in self:
            if stay.state == "completed":
                raise UserError(_("A completed stay cannot be cancelled."))
            stay.state = "cancelled"
        return True

    def action_create_invoice(self):
        for stay in self:
            if stay.invoice_id:
                raise UserError(_("An invoice already exists for this stay."))
            if stay.state != "completed":
                raise UserError(_("Complete the stay before invoicing."))
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", stay.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_("No sales journal found for this company."))
            invoice = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": stay.dog_id.owner_id.id,
                "journal_id": journal.id,
                "company_id": stay.company_id.id,
                "invoice_date": fields.Date.context_today(stay),
                "invoice_origin": stay.name,
                "invoice_line_ids": [(0, 0, {
                    "name": "%s - %s (%s days)" % (
                        stay.course_id.name or _("Board & train"),
                        stay.dog_id.name or "", stay.days_count),
                    "quantity": float(stay.days_count or 0),
                    "price_unit": stay.price_per_day or 0.0,
                })],
            })
            stay.invoice_id = invoice.id
        return True

    def action_open_invoice(self):
        self.ensure_one()
        if not self.invoice_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.invoice_id.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.model
    def cron_stay_end_reminders(self):
        tomorrow = fields.Date.context_today(self) + timedelta(days=1)
        stays = self.search([
            ("state", "=", "ongoing"),
            ("end_reminder_sent", "=", False),
            ("date_end", "=", tomorrow),
        ])
        for stay in stays:
            partner = stay.dog_id.owner_id
            if partner and partner.email:
                self.env["mail.mail"].create({
                    "subject": _("Pickup tomorrow: %s ends the stay") % stay.dog_id.name,
                    "body_html": _(
                        "<p>Hello,</p><p>The board &amp; train stay of "
                        "<b>%(dog)s</b> ends tomorrow (%(date)s). "
                        "We will hand you the daily report card and the "
                        "homework program at pickup.</p>",
                        dog=stay.dog_id.name or "", date=stay.date_end),
                    "email_to": partner.email,
                    "model": "dog.stay",
                    "res_id": stay.id,
                }).send()
            stay.end_reminder_sent = True
        return True


class DogStayReport(models.Model):
    _name = "dog.stay.report"
    _description = "Daily Stay Report"
    _order = "stay_id, date, id"

    stay_id = fields.Many2one(
        "dog.stay", required=True, ondelete="cascade")
    date = fields.Date(
        required=True, default=fields.Date.context_today)
    trainer_id = fields.Many2one(
        "res.users", string="Trainer",
        default=lambda self: self.env.user)
    activities = fields.Text(
        string="Activities",
        help="Training and play of the day...")
    appetite = fields.Selection(
        [("good", "Good"), ("reduced", "Reduced"), ("poor", "Poor")],
        default="good")
    behavior_notes = fields.Text(string="Behavior")
    homework = fields.Text(
        string="Homework for the owner",
        help="Exercises to practise at home after the stay.")

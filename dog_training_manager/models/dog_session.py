# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

SESSION_STATES = [
    ("draft", "Open for booking"),
    ("confirmed", "Confirmed"),
    ("completed", "Completed"),
    ("cancelled", "Cancelled"),
]
COUNTED_STATES = ("booked", "attended", "no_show")


class DogSession(models.Model):
    _name = "dog.session"
    _description = "Training Session"
    _order = "date_start, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(compute="_compute_name", store=True)
    course_id = fields.Many2one(
        "dog.course", string="Course", required=True, tracking=True)
    trainer_id = fields.Many2one(
        "res.users", string="Trainer", required=True,
        default=lambda self: self.env.user,
        domain="[('share', '=', False)]")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    state = fields.Selection(
        SESSION_STATES, default="draft", required=True, tracking=True)

    date_start = fields.Datetime(
        string="Starts", required=True,
        default=lambda self: (fields.Datetime.now() + timedelta(days=7)).replace(
            hour=18, minute=0, second=0, microsecond=0))
    date_end = fields.Datetime(
        string="Ends", required=True,
        default=lambda self: (fields.Datetime.now() + timedelta(days=7)).replace(
            hour=19, minute=0, second=0, microsecond=0))
    location = fields.Char(
        string="Location", help="Training centre, park, client's home...")

    seats_total = fields.Integer(string="Dog capacity", default=8, required=True)
    price_per_dog = fields.Monetary(
        string="Price per dog", currency_field="currency_id")
    session_notes = fields.Text(
        string="Session focus",
        help="What this session works on (may differ from the program)")

    registration_ids = fields.One2many(
        "dog.registration", "session_id", string="Registrations")
    seats_booked = fields.Integer(
        compute="_compute_seats", store=True, string="Dogs booked")
    seats_waitlist = fields.Integer(
        compute="_compute_seats", store=True, string="Dogs waiting")
    seats_remaining = fields.Integer(
        compute="_compute_seats", store=True, string="Places remaining")
    fill_rate = fields.Float(
        compute="_compute_seats", store=True, string="Fill rate (%)")

    reminder_sent = fields.Boolean(readonly=True, copy=False)

    @api.depends("course_id.name", "date_start")
    def _compute_name(self):
        for session in self:
            label = session.course_id.name or _("Training session")
            if session.date_start:
                label = "%s - %s" % (
                    label, session.date_start.strftime("%Y-%m-%d %H:%M"))
            session.name = label

    @api.depends("registration_ids.state", "seats_total")
    def _compute_seats(self):
        for session in self:
            booked = len(session.registration_ids.filtered(
                lambda r: r.state in COUNTED_STATES))
            waiting = len(session.registration_ids.filtered(
                lambda r: r.state == "waitlist"))
            session.seats_booked = booked
            session.seats_waitlist = waiting
            session.seats_remaining = max(0, (session.seats_total or 0) - booked)
            session.fill_rate = (
                100.0 * booked / session.seats_total
                if session.seats_total else 0.0)

    @api.onchange("course_id")
    def _onchange_course(self):
        if self.course_id:
            self.price_per_dog = self.course_id.price
            if not self.seats_total:
                self.seats_total = self.course_id.max_dogs

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for session in self:
            if (session.date_start and session.date_end
                    and session.date_end <= session.date_start):
                raise ValidationError(_("Session end must be after its start."))

    def _promote_waitlist(self):
        self.ensure_one()
        promoted = 0
        waiting = self.registration_ids.filtered(
            lambda r: r.state == "waitlist").sorted(
                key=lambda r: (r.create_date or fields.Datetime.now(), r.id))
        for registration in waiting:
            if self.seats_remaining > 0:
                registration.state = "booked"
                promoted += 1
            else:
                break
        return promoted

    def action_confirm(self):
        for session in self:
            if session.state != "draft":
                raise UserError(_("Only an open session can be confirmed."))
            minimum = session.course_id.min_dogs or 0
            if session.seats_booked < minimum:
                raise UserError(_(
                    "Minimum dogs not reached: %s booked, %s required "
                    "by the course program.") % (session.seats_booked, minimum))
            session.state = "confirmed"
        return True

    def action_complete(self):
        for session in self:
            if session.state not in ("draft", "confirmed"):
                raise UserError(_("Only an open or confirmed session can be completed."))
            session.state = "completed"
        return True

    def action_cancel(self):
        for session in self:
            if session.state == "completed":
                raise UserError(_("A completed session cannot be cancelled."))
            session.write({"state": "cancelled"})
            session.registration_ids.filtered(
                lambda r: r.state in ("booked", "waitlist")).write(
                    {"state": "cancelled"})
        return True

    def action_reset_draft(self):
        for session in self:
            if session.state != "cancelled":
                raise UserError(_("Only a cancelled session can be reopened."))
            session.write({"state": "draft", "reminder_sent": False})
        return True

    @api.model
    def _send_mail(self, registration, subject, body):
        email = registration.dog_id.owner_id.email \
            if registration.dog_id and registration.dog_id.owner_id else False
        if not email:
            return False
        return self.env["mail.mail"].create({
            "subject": subject,
            "body_html": body,
            "email_to": email,
            "model": "dog.session",
            "res_id": registration.session_id.id,
        }).send()

    @api.model
    def cron_promote_waitlists(self):
        sessions = self.search([
            ("state", "in", ["draft", "confirmed"]),
            ("date_start", ">=", fields.Datetime.now()),
            ("seats_waitlist", ">", 0),
        ])
        for session in sessions:
            session._promote_waitlist()
        return True

    @api.model
    def cron_session_reminders(self):
        tomorrow = fields.Date.context_today(self) + timedelta(days=1)
        sessions = self.search([
            ("state", "in", ["draft", "confirmed"]),
            ("reminder_sent", "=", False),
            ("date_start", ">=", fields.Datetime.to_string(tomorrow)),
            ("date_start", "<",
             fields.Datetime.to_string(tomorrow + timedelta(days=1))),
        ])
        for session in sessions:
            for registration in session.registration_ids.filtered(
                    lambda r: r.state in ("booked", "attended")):
                owner = registration.dog_id.owner_id
                self._send_mail(
                    registration,
                    _("Tomorrow: %s with %s") % (
                        session.course_id.name or "", registration.dog_id.name),
                    _("<p>Hello,</p><p>The training session <b>%(session)s</b> "
                      "with <b>%(dog)s</b> starts tomorrow at <b>%(when)s</b> "
                      "(%(location)s). Please arrive a few minutes early.</p>",
                      session=session.course_id.name or "",
                      dog=registration.dog_id.name or "",
                      when=session.date_start,
                      location=session.location or ""))
            session.reminder_sent = True
        return True


class DogRegistration(models.Model):
    _name = "dog.registration"
    _description = "Training Registration"
    _order = "session_id, create_date, id"
    _inherit = ["mail.thread"]

    name = fields.Char(compute="_compute_name", store=True)
    session_id = fields.Many2one(
        "dog.session", string="Session", required=True,
        ondelete="cascade", tracking=True)
    dog_id = fields.Many2one(
        "dog.dog", string="Dog", required=True, tracking=True)
    owner_id = fields.Many2one(
        related="dog_id.owner_id", store=True, readonly=True,
        string="Owner")
    course_id = fields.Many2one(
        related="session_id.course_id", store=True, readonly=True)
    price_per_dog = fields.Monetary(
        string="Price", currency_field="currency_id")
    state = fields.Selection(
        [("booked", "Booked"), ("waitlist", "Waiting list"),
         ("attended", "Attended"), ("no_show", "No show"),
         ("cancelled", "Cancelled")],
        default="booked", required=True, tracking=True)
    goals_notes = fields.Text(
        string="Owner goals / notes",
        help="What the owner wants to work on with this dog.")
    company_id = fields.Many2one(
        related="session_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="session_id.currency_id", store=True, readonly=True)
    invoice_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False)
    invoice_count = fields.Integer(compute="_compute_invoice_count")

    @api.depends("dog_id.name", "session_id.name")
    def _compute_name(self):
        for registration in self:
            registration.name = registration.dog_id.name or ""

    def _compute_invoice_count(self):
        for registration in self:
            registration.invoice_count = 1 if registration.invoice_id else 0

    @api.onchange("session_id")
    def _onchange_session(self):
        if self.session_id:
            self.price_per_dog = self.session_id.price_per_dog

    @api.constrains("state", "session_id", "dog_id")
    def _check_capacity_and_duplicate(self):
        for registration in self:
            session = registration.session_id
            if not session or session.state == "cancelled":
                continue
            others = session.registration_ids.filtered(
                lambda r: r.id != registration.id
                and r.state != "cancelled")
            if any(r.dog_id.id == registration.dog_id.id for r in others):
                raise ValidationError(_(
                    "Dog %s is already registered for this session.") % (
                        registration.dog_id.name))
            if registration.state not in COUNTED_STATES:
                continue
            booked = len(session.registration_ids.filtered(
                lambda r: r.id != registration.id
                and r.state in COUNTED_STATES))
            if booked + 1 > (session.seats_total or 0):
                raise ValidationError(_(
                    "No place left in this session (%s dogs booked on "
                    "%s). Use the waiting list instead.") % (
                        booked, session.seats_total))

    def action_mark_attended(self):
        for registration in self:
            registration.state = "attended"
        return True

    def action_mark_no_show(self):
        for registration in self:
            registration.state = "no_show"
        return True

    def action_cancel(self):
        sessions = self.mapped("session_id")
        for registration in self:
            registration.state = "cancelled"
        for session in sessions:
            if session.state in ("draft", "confirmed"):
                session._promote_waitlist()
        return True

    def action_join_waitlist(self):
        for registration in self:
            registration.state = "waitlist"
        return True

    def action_create_invoice(self):
        for registration in self:
            if registration.invoice_id:
                raise UserError(_("An invoice already exists for this registration."))
            if registration.state not in COUNTED_STATES:
                raise UserError(_(
                    "Only a booked, attended or no-show registration "
                    "can be invoiced."))
            session = registration.session_id
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", registration.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_("No sales journal found for this company."))
            invoice = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": registration.dog_id.owner_id.id,
                "journal_id": journal.id,
                "company_id": registration.company_id.id,
                "invoice_date": fields.Date.context_today(registration),
                "invoice_origin": session.name,
                "invoice_line_ids": [(0, 0, {
                    "name": "%s - %s (%s)" % (
                        session.course_id.name or _("Training"),
                        registration.dog_id.name or "",
                        session.date_start),
                    "quantity": 1.0,
                    "price_unit": registration.price_per_dog or 0.0,
                })],
            })
            registration.invoice_id = invoice.id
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

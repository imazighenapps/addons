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


class CookingSession(models.Model):
    _name = "cooking.session"
    _description = "Cooking Session"
    _order = "date_start, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(compute="_compute_name", store=True)
    course_id = fields.Many2one(
        "cooking.course", string="Course", required=True, tracking=True)
    chef_id = fields.Many2one(
        "res.users", string="Chef instructor", required=True,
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
            hour=21, minute=0, second=0, microsecond=0))
    location = fields.Char(
        string="Kitchen / location", help="e.g. Main kitchen, Studio B")

    seats_total = fields.Integer(string="Seats (capacity)", default=12, required=True)
    price_per_person = fields.Monetary(
        string="Price per person", currency_field="currency_id")
    menu_details = fields.Text(
        string="Menu for this session",
        help="Dishes actually cooked in this session (may differ from the course program)")

    registration_ids = fields.One2many(
        "cooking.registration", "session_id", string="Registrations")
    ingredient_ids = fields.One2many(
        "cooking.ingredient.line", "session_id", string="Ingredients")

    seats_booked = fields.Integer(
        compute="_compute_seats", store=True, string="Seats booked")
    seats_waitlist = fields.Integer(
        compute="_compute_seats", store=True, string="Seats waiting")
    seats_remaining = fields.Integer(
        compute="_compute_seats", store=True, string="Seats remaining")
    fill_rate = fields.Float(
        compute="_compute_seats", store=True, string="Fill rate (%)")
    ingredient_cost = fields.Monetary(
        compute="_compute_ingredient_cost", store=True,
        string="Ingredient cost", currency_field="currency_id")

    notes = fields.Text(
        string="Chef notes", help="Internal preparation notes for the team")

    reminder_sent = fields.Boolean(readonly=True, copy=False)

    @api.depends("course_id.name", "date_start")
    def _compute_name(self):
        for session in self:
            label = session.course_id.name or _("Cooking session")
            if session.date_start:
                label = "%s - %s" % (
                    label, session.date_start.strftime("%Y-%m-%d %H:%M"))
            session.name = label

    @api.depends("registration_ids.seats", "registration_ids.state",
                 "seats_total")
    def _compute_seats(self):
        for session in self:
            booked = 0
            waiting = 0
            for registration in session.registration_ids:
                if registration.state in COUNTED_STATES:
                    booked += registration.seats or 0
                elif registration.state == "waitlist":
                    waiting += registration.seats or 0
            session.seats_booked = booked
            session.seats_waitlist = waiting
            session.seats_remaining = max(0, (session.seats_total or 0) - booked)
            session.fill_rate = (
                100.0 * booked / session.seats_total
                if session.seats_total else 0.0)

    @api.depends("ingredient_ids.total_cost")
    def _compute_ingredient_cost(self):
        for session in self:
            session.ingredient_cost = sum(
                session.ingredient_ids.mapped("total_cost"))

    @api.onchange("course_id")
    def _onchange_course(self):
        if self.course_id:
            self.price_per_person = self.course_id.price_per_person
            if not self.seats_total:
                self.seats_total = self.course_id.max_participants

    @api.constrains("date_start", "date_end", "seats_total",
                    "registration_ids")
    def _check_dates_and_seats(self):
        for session in self:
            if (session.date_start and session.date_end
                    and session.date_end <= session.date_start):
                raise ValidationError(
                    _("The session end must be after its start."))
            if session.seats_total and session.seats_total < 0:
                raise ValidationError(_("Seats cannot be negative."))

    def _promote_waitlist(self):
        """Promote waiting registrations (FIFO) while seats remain."""
        self.ensure_one()
        promoted = 0
        waiting = self.registration_ids.filtered(
            lambda r: r.state == "waitlist").sorted(
                key=lambda r: (r.create_date or fields.Datetime.now(), r.id))
        for registration in waiting:
            if (registration.seats or 0) <= self.seats_remaining:
                registration.state = "booked"
                promoted += 1
            else:
                break
        return promoted

    def action_confirm(self):
        for session in self:
            if session.state != "draft":
                raise UserError(_("Only an open session can be confirmed."))
            minimum = session.course_id.min_participants or 0
            if session.seats_booked < minimum:
                raise UserError(_(
                    "Minimum participants not reached: %s booked, %s "
                    "required by the course program.") % (
                        session.seats_booked, minimum))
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
            active = session.registration_ids.filtered(
                lambda r: r.state in ("booked", "waitlist"))
            active.write({"state": "cancelled"})
        return True

    def action_reset_draft(self):
        for session in self:
            if session.state != "cancelled":
                raise UserError(_("Only a cancelled session can be reopened."))
            session.write({"state": "draft", "reminder_sent": False})
        return True

    # ------------------------------------------------------------------
    # Reminders
    # ------------------------------------------------------------------
    @api.model
    def _send_mail(self, registration, subject, body):
        email = registration.contact_email or (
            registration.partner_id.email if registration.partner_id else False)
        if not email:
            return False
        return self.env["mail.mail"].create({
            "subject": subject,
            "body_html": body,
            "email_to": email,
            "model": "cooking.session",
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
                self._send_mail(
                    registration,
                    _("Tomorrow: %s") % session.name,
                    _("<p>Hello %(name)s,</p><p>Your cooking class "
                      "<b>%(session)s</b> starts tomorrow at <b>%(when)s</b> "
                      "(%(location)s). Please arrive 10 minutes early and "
                      "bring an apron.</p>",
                      name=registration.participant_name or "",
                      session=session.course_id.name or "",
                      when=session.date_start,
                      location=session.location or ""))
            session.reminder_sent = True
        return True


class CookingRegistration(models.Model):
    _name = "cooking.registration"
    _description = "Cooking Registration"
    _order = "session_id, create_date, id"
    _inherit = ["mail.thread"]

    name = fields.Char(compute="_compute_name", store=True)
    session_id = fields.Many2one(
        "cooking.session", string="Session", required=True,
        ondelete="cascade", tracking=True)
    course_id = fields.Many2one(
        related="session_id.course_id", store=True, readonly=True)
    partner_id = fields.Many2one(
        "res.partner", string="Client (payer)", required=True,
        domain="[('customer_rank', '>', 0)]")
    participant_name = fields.Char(string="Participant name")
    contact_email = fields.Char(string="Contact email")
    contact_phone = fields.Char(string="Contact phone")
    seats = fields.Integer(string="Seats", default=1, required=True)
    price_per_person = fields.Monetary(
        string="Price per person", currency_field="currency_id")
    total_amount = fields.Monetary(
        compute="_compute_total", store=True, string="Total",
        currency_field="currency_id")
    state = fields.Selection(
        [("booked", "Booked"), ("waitlist", "Waiting list"),
         ("attended", "Attended"), ("no_show", "No show"),
         ("cancelled", "Cancelled")],
        default="booked", required=True, tracking=True)
    dietary_notes = fields.Text(
        string="Dietary / allergies",
        help="Allergies and dietary requirements — highlighted on the session sheet.")
    source = fields.Selection(
        [("online", "Online"), ("phone", "Phone"),
         ("walk_in", "Walk-in"), ("corporate", "Corporate")],
        default="online")
    company_id = fields.Many2one(
        related="session_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="session_id.currency_id", store=True, readonly=True)
    invoice_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False)
    invoice_count = fields.Integer(compute="_compute_invoice_count")

    @api.depends("participant_name", "partner_id.name", "session_id.name")
    def _compute_name(self):
        for registration in self:
            label = registration.participant_name or registration.partner_id.name or ""
            registration.name = label

    @api.depends("seats", "price_per_person")
    def _compute_total(self):
        for registration in self:
            registration.total_amount = (
                (registration.seats or 0) * (registration.price_per_person or 0.0))

    def _compute_invoice_count(self):
        for registration in self:
            registration.invoice_count = 1 if registration.invoice_id else 0

    @api.onchange("session_id")
    def _onchange_session(self):
        if self.session_id:
            self.price_per_person = self.session_id.price_per_person

    @api.onchange("partner_id")
    def _onchange_partner(self):
        if self.partner_id:
            if not self.participant_name:
                self.participant_name = self.partner_id.name
            if not self.contact_email:
                self.contact_email = self.partner_id.email
            if not self.contact_phone:
                self.contact_phone = self.partner_id.phone

    @api.constrains("seats", "state", "session_id")
    def _check_seats_capacity(self):
        for registration in self:
            if (registration.seats or 0) <= 0:
                raise ValidationError(_("A registration needs at least one seat."))
            if registration.state not in COUNTED_STATES:
                continue
            session = registration.session_id
            if not session or session.state == "cancelled":
                continue
            others = session.registration_ids.filtered(
                lambda r: r.id != registration.id
                and r.state in COUNTED_STATES)
            booked = sum(others.mapped("seats"))
            if booked + registration.seats > (session.seats_total or 0):
                raise ValidationError(_(
                    "Not enough seats left in this session (%s booked "
                    "on %s). Use the waiting list instead.") % (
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
            if registration.state == "cancelled":
                raise UserError(_("A cancelled registration cannot be invoiced."))
            session = registration.session_id
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", registration.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_("No sales journal found for this company."))
            invoice = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": registration.partner_id.id,
                "journal_id": journal.id,
                "company_id": registration.company_id.id,
                "invoice_date": fields.Date.context_today(registration),
                "invoice_origin": session.name,
                "invoice_line_ids": [(0, 0, {
                    "name": "%s - %s" % (
                        session.course_id.name or _("Cooking class"),
                        session.date_start),
                    "quantity": registration.seats,
                    "price_unit": registration.price_per_person or 0.0,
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


class CookingIngredientLine(models.Model):
    _name = "cooking.ingredient.line"
    _description = "Session Ingredient"
    _order = "session_id, id"

    session_id = fields.Many2one(
        "cooking.session", required=True, ondelete="cascade")
    product_id = fields.Many2one("product.product", string="Product")
    name = fields.Char(required=True)
    quantity_per_person = fields.Float(
        string="Qty per person", default=1.0, required=True)
    unit = fields.Char(string="Unit", help="g, ml, pcs, tbsp...")
    unit_cost = fields.Monetary(
        string="Cost per unit", currency_field="currency_id",
        help="Leave empty to use the product cost.")
    currency_id = fields.Many2one(
        related="session_id.currency_id", store=True, readonly=True)
    total_quantity = fields.Float(
        compute="_compute_total", store=True, string="Total quantity")
    total_cost = fields.Monetary(
        compute="_compute_total", store=True, string="Total cost",
        currency_field="currency_id")

    @api.depends("quantity_per_person", "session_id.seats_booked",
                 "session_id.seats_total", "unit_cost",
                 "product_id.standard_price")
    def _compute_total(self):
        for line in self:
            booked = line.session_id.seats_booked or 0
            base = booked or line.session_id.seats_total or 0
            line.total_quantity = (line.quantity_per_person or 0.0) * base
            cost = line.unit_cost or (
                line.product_id.standard_price if line.product_id else 0.0)
            line.total_cost = line.total_quantity * cost

    @api.onchange("product_id")
    def _onchange_product(self):
        if self.product_id:
            self.name = self.product_id.display_name

# -*- coding: utf-8 -*-
import math
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

BOOKING_STATES = [
    ("draft", "Hold"),
    ("confirmed", "Confirmed"),
    ("completed", "Completed"),
    ("invoiced", "Invoiced"),
    ("cancelled", "Cancelled"),
]

SETUP_STYLES = [
    ("banquet", "Banquet"),
    ("theatre", "Theatre"),
    ("cocktail", "Cocktail"),
    ("classroom", "Classroom"),
    ("dinner_dance", "Dinner & dance"),
]

CAPACITY_FIELD = {
    "banquet": "capacity_banquet",
    "theatre": "capacity_theatre",
    "cocktail": "capacity_cocktail",
    "classroom": "capacity_classroom",
    "dinner_dance": "capacity_banquet",
}

GUESTS_PER_TABLE = {
    "banquet": 8,
    "theatre": 12,
    "cocktail": 15,
    "classroom": 4,
    "dinner_dance": 10,
}


def _at(days, hour):
    return (fields.Datetime.now() + timedelta(days=days)).replace(
        hour=hour, minute=0, second=0, microsecond=0)


class VenueBooking(models.Model):
    _name = "venue.booking"
    _description = "Event Booking"
    _order = "event_start, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(
        default=lambda self: _("New"), copy=False, readonly=True, index=True)
    event_title = fields.Char(
        string="Event title",
        help="e.g. Smith & Lee wedding, Annual company seminar")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    state = fields.Selection(
        BOOKING_STATES, default="draft", required=True, tracking=True)
    event_type = fields.Selection(
        [("wedding", "Wedding"), ("corporate", "Corporate"),
         ("private", "Private party"), ("celebration", "Celebration"),
         ("other", "Other")],
        default="wedding", required=True)

    customer_id = fields.Many2one(
        "res.partner", string="Client", required=True,
        domain="[('customer_rank', '>', 0)]", tracking=True)
    space_ids = fields.Many2many(
        "venue.space", string="Spaces", required=True, tracking=True,
        relation="venue_booking_space_rel", column1="booking_id",
        column2="space_id")
    primary_space_id = fields.Many2one(
        "venue.space", string="Main space", compute="_compute_primary_space",
        store=True)

    setup_from = fields.Datetime(
        string="Setup from", required=True, default=lambda self: _at(30, 8))
    event_start = fields.Datetime(
        string="Event start", required=True, default=lambda self: _at(30, 16))
    event_end = fields.Datetime(
        string="Event end", required=True, default=lambda self: _at(30, 23))
    teardown_until = fields.Datetime(
        string="Teardown until", required=True, default=lambda self: _at(31, 2))
    hold_expiry = fields.Datetime(
        string="Hold expires on",
        default=lambda self: fields.Datetime.now() + timedelta(days=7))

    setup_style = fields.Selection(
        SETUP_STYLES, default="banquet", required=True)
    guest_expected = fields.Integer(string="Guests expected", default=100)
    guest_actual = fields.Integer(string="Guests attended")
    tables_needed = fields.Integer(
        compute="_compute_setup", store=True, string="Tables needed")
    chairs_needed = fields.Integer(
        compute="_compute_setup", store=True, string="Chairs needed")
    capacity_total = fields.Integer(
        compute="_compute_setup", store=True,
        string="Capacity for this setup")
    is_over_capacity = fields.Boolean(
        compute="_compute_setup", store=True, string="Over capacity")

    rental_fee = fields.Monetary(
        compute="_compute_amounts", store=True, string="Space rental fee",
        currency_field="currency_id")
    line_ids = fields.One2many(
        "venue.booking.line", "booking_id", string="Extras and charges")
    amount_extras = fields.Monetary(
        compute="_compute_amounts", store=True, string="Extras & charges")
    amount_untaxed = fields.Monetary(
        compute="_compute_amounts", store=True, string="Untaxed")
    amount_tax = fields.Monetary(
        compute="_compute_amounts", store=True, string="Taxes")
    amount_total = fields.Monetary(
        compute="_compute_amounts", store=True, string="Total")

    milestone_ids = fields.One2many(
        "venue.milestone", "booking_id", string="Payment schedule")
    amount_paid = fields.Monetary(
        compute="_compute_paid", store=True, string="Paid by milestones")
    vendor_ids = fields.One2many(
        "venue.vendor.line", "booking_id", string="Vendors")

    access_notes = fields.Text(
        string="Access and logistics",
        help="Gate codes, parking, service entrance, load-in constraints...")
    internal_notes = fields.Text(
        string="Internal notes",
        help="Team briefing, things to prepare, watch-outs...")
    incidents_notes = fields.Text(string="Post-event incidents")

    invoice_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False)
    invoice_count = fields.Integer(compute="_compute_invoice_count")

    event_reminder_sent = fields.Boolean(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "venue.booking") or _("New")
        return super().create(vals_list)

    @api.depends("space_ids")
    def _compute_primary_space(self):
        for booking in self:
            booking.primary_space_id = (
                booking.space_ids[:1].id or False)

    @api.depends("setup_style", "guest_expected", "space_ids",
                 "space_ids.capacity_banquet", "space_ids.capacity_theatre",
                 "space_ids.capacity_cocktail", "space_ids.capacity_classroom")
    def _compute_setup(self):
        for booking in self:
            guests = booking.guest_expected or 0
            per_table = GUESTS_PER_TABLE.get(booking.setup_style, 8)
            booking.tables_needed = math.ceil(guests / per_table) if guests else 0
            booking.chairs_needed = 0 if booking.setup_style == "cocktail" else guests
            field_name = CAPACITY_FIELD.get(booking.setup_style, "capacity_banquet")
            booking.capacity_total = sum(
                space[field_name] or 0 for space in booking.space_ids)
            booking.is_over_capacity = bool(
                booking.capacity_total and guests > booking.capacity_total)

    def _space_fee_for(self, space):
        if (self.event_start and self.event_start.weekday() >= 5
                and space.weekend_rate):
            return space.weekend_rate
        return space.day_rate or 0.0

    @api.depends("space_ids", "space_ids.day_rate", "space_ids.weekend_rate",
                 "event_start", "line_ids.price_subtotal",
                 "line_ids.price_tax")
    def _compute_amounts(self):
        for booking in self:
            booking.rental_fee = sum(
                booking._space_fee_for(space) for space in booking.space_ids)
            extras = sum(booking.line_ids.mapped("price_subtotal"))
            booking.amount_extras = extras
            booking.amount_untaxed = booking.rental_fee + extras
            booking.amount_tax = sum(booking.line_ids.mapped("price_tax"))
            booking.amount_total = booking.amount_untaxed + booking.amount_tax

    @api.depends("milestone_ids.amount", "milestone_ids.paid")
    def _compute_paid(self):
        for booking in self:
            booking.amount_paid = sum(booking.milestone_ids.filtered(
                lambda m: m.paid).mapped("amount"))

    def _compute_invoice_count(self):
        for booking in self:
            booking.invoice_count = 1 if booking.invoice_id else 0

    @api.constrains("space_ids", "setup_from", "teardown_until", "state")
    def _check_space_overlap(self):
        for booking in self:
            if booking.state == "cancelled":
                continue
            start = booking.setup_from or booking.event_start
            end = booking.teardown_until or booking.event_end
            if start and end and end <= start:
                raise ValidationError(
                    _("Teardown must end after setup starts."))
            if not (booking.space_ids and start and end):
                continue
            others = self.search([
                ("id", "!=", booking.id),
                ("state", "!=", "cancelled"),
                ("space_ids", "in", booking.space_ids.ids),
                ("setup_from", "<", end),
                ("teardown_until", ">", start),
            ])
            # The search above may miss bookings stored with only
            # event dates; also check the event window itself.
            if not others:
                others = self.search([
                    ("id", "!=", booking.id),
                    ("state", "!=", "cancelled"),
                    ("space_ids", "in", booking.space_ids.ids),
                    ("event_start", "<", end),
                    ("event_end", ">", start),
                ])
            if others:
                raise ValidationError(
                    _("Space already booked by '%s' over this period.")
                    % others[0].name)

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def _generate_milestones(self):
        event_date = (self.event_start or fields.Datetime.now()).date()
        total = self.amount_total
        specs = [
            (_("Deposit on signature"), 30, fields.Date.context_today(self)),
            (_("Second payment"), 40, event_date - timedelta(days=30)),
            (_("Balance"), 30, event_date - timedelta(days=15)),
        ]
        amounts = []
        remaining = total
        for index, (_label, _pct, _due) in enumerate(specs):
            if index == len(specs) - 1:
                amounts.append(remaining)
            else:
                amount = round(total * _pct / 100.0, 2)
                amounts.append(amount)
                remaining = round(remaining - amount, 2)
        for (label, _pct, due), amount in zip(specs, amounts):
            self.env["venue.milestone"].create({
                "booking_id": self.id,
                "label": label,
                "due_date": due,
                "amount": amount,
            })

    def action_confirm(self):
        for booking in self:
            if booking.state != "draft":
                raise UserError(_("Only a hold can be confirmed."))
            if booking.is_over_capacity:
                raise UserError(_(
                    "Expected guests (%s) exceed the capacity of the "
                    "selected spaces for %s setup (%s).") % (
                        booking.guest_expected, booking.setup_style,
                        booking.capacity_total))
            booking.write({"state": "confirmed", "hold_expiry": False})
            if not booking.milestone_ids and booking.amount_total > 0:
                booking._generate_milestones()
        return True

    def action_complete(self):
        for booking in self:
            if booking.state != "confirmed":
                raise UserError(_("Only a confirmed booking can be completed."))
            event_date = (booking.event_start or fields.Datetime.now()).date()
            unpaid = booking.milestone_ids.filtered(
                lambda m: not m.paid and m.due_date and m.due_date <= event_date)
            if unpaid:
                raise UserError(_(
                    "Payment milestones due before the event are still "
                    "unpaid: %s. Record the payments first.") % (
                        ", ".join(unpaid.mapped("label"))))
            booking.state = "completed"
        return True

    def action_create_invoice(self):
        for booking in self:
            if booking.invoice_id:
                raise UserError(_("An invoice already exists for this booking."))
            if booking.state not in ("completed", "invoiced"):
                raise UserError(_(
                    "The event must be completed before invoicing."))
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", booking.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_("No sales journal found for this company."))
            lines = []
            for space in booking.space_ids:
                lines.append((0, 0, {
                    "name": _("Venue rental - %s") % space.name,
                    "quantity": 1.0,
                    "price_unit": booking._space_fee_for(space),
                }))
            for line in booking.line_ids:
                lines.append((0, 0, {
                    "name": line.description,
                    "quantity": line.quantity,
                    "price_unit": line.price_unit,
                    "discount": line.discount,
                    "tax_ids": [(6, 0, line.tax_ids.ids)],
                    "product_id": line.product_id.id or False,
                }))
            invoice = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": booking.customer_id.id,
                "journal_id": journal.id,
                "company_id": booking.company_id.id,
                "invoice_date": fields.Date.context_today(booking),
                "invoice_origin": booking.name,
                "invoice_line_ids": lines,
            })
            booking.write({"invoice_id": invoice.id, "state": "invoiced"})
        return True

    def action_cancel(self):
        for booking in self:
            if booking.invoice_id:
                raise UserError(_("Cancel the invoice before cancelling."))
            booking.state = "cancelled"
        return True

    def action_reset_draft(self):
        for booking in self:
            if booking.invoice_id:
                raise UserError(_("This booking is already invoiced."))
            booking.write({
                "state": "draft",
                "hold_expiry": fields.Datetime.now() + timedelta(days=7),
                "event_reminder_sent": False,
            })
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

    # ------------------------------------------------------------------
    # Automated reminders
    # ------------------------------------------------------------------
    @api.model
    def _send_mail(self, booking, subject, body):
        partner = booking.customer_id
        if not partner or not partner.email:
            return False
        return self.env["mail.mail"].create({
            "subject": subject,
            "body_html": body,
            "email_to": partner.email,
            "model": "venue.booking",
            "res_id": booking.id,
        }).send()

    @api.model
    def cron_expire_holds(self):
        now = fields.Datetime.now()
        holds = self.search([
            ("state", "=", "draft"),
            ("hold_expiry", "!=", False),
            ("hold_expiry", "<=", now),
        ])
        for booking in holds:
            booking.write({"state": "cancelled"})
            booking.message_post(body=_(
                "Hold expired automatically and the booking was cancelled."))
        return True

    @api.model
    def cron_milestone_reminders(self):
        today = fields.Date.context_today(self)
        horizon = today + timedelta(days=7)
        milestones = self.env["venue.milestone"].search([
            ("paid", "=", False),
            ("reminder_sent", "=", False),
            ("due_date", "!=", False),
            ("due_date", "<=", horizon),
            ("booking_id.state", "in", ["confirmed", "completed"]),
        ])
        by_booking = {}
        for milestone in milestones:
            by_booking.setdefault(milestone.booking_id.id, []).append(milestone)
        for booking_id, booking_milestones in by_booking.items():
            booking = self.browse(booking_id)
            details = "".join(
                "<li>%s: %s (due %s)</li>" % (
                    m.label, m.amount, m.due_date)
                for m in booking_milestones)
            self._send_mail(
                booking,
                _("Payment reminder for your event on %s") % booking.event_start,
                _("<p>Hello %(customer)s,</p><p>The following payments for "
                  "your event <b>%(title)s</b> are coming due:</p><ul>"
                  "%(details)s</ul>",
                  customer=booking.customer_id.name or "",
                  title=booking.event_title or booking.name,
                  details=details))
            self.env["venue.milestone"].browse(
                [m.id for m in booking_milestones]).write(
                    {"reminder_sent": True})
        return True

    @api.model
    def cron_event_reminders(self):
        target = fields.Date.context_today(self) + timedelta(days=7)
        bookings = self.search([
            ("state", "=", "confirmed"),
            ("event_reminder_sent", "=", False),
            ("event_start", ">=", fields.Datetime.to_string(target)),
            ("event_start", "<",
             fields.Datetime.to_string(target + timedelta(days=1))),
        ])
        for booking in bookings:
            self._send_mail(
                booking,
                _("Your event in 7 days: final details needed"),
                _("<p>Hello %(customer)s,</p><p>Your event <b>%(title)s</b> "
                  "starts on <b>%(date)s</b>. Please send us your final "
                  "guest count and timeline.</p>",
                  customer=booking.customer_id.name or "",
                  title=booking.event_title or booking.name,
                  date=booking.event_start))
            booking.event_reminder_sent = True
        return True


class VenueBookingLine(models.Model):
    _name = "venue.booking.line"
    _description = "Booking Extra or Charge Line"
    _order = "booking_id, line_type, id"

    booking_id = fields.Many2one(
        "venue.booking", required=True, ondelete="cascade")
    line_type = fields.Selection(
        [("extra", "Extra"), ("overtime", "Overtime"),
         ("damage", "Damage"), ("cleaning", "Cleaning"),
         ("charge", "Charge")],
        default="extra", required=True)
    product_id = fields.Many2one("product.product", string="Product")
    description = fields.Char(required=True)
    quantity = fields.Float(default=1.0, required=True)
    price_unit = fields.Float(required=True)
    discount = fields.Float(string="Discount (%)")
    tax_ids = fields.Many2many("account.tax", string="Taxes")
    currency_id = fields.Many2one(
        related="booking_id.currency_id", store=True, readonly=True)
    price_subtotal = fields.Monetary(
        compute="_compute_totals", store=True, string="Subtotal")
    price_tax = fields.Monetary(
        compute="_compute_totals", store=True, string="Taxes")

    @api.depends("quantity", "price_unit", "discount", "tax_ids")
    def _compute_totals(self):
        for line in self:
            subtotal = line.quantity * line.price_unit * (
                1 - (line.discount or 0.0) / 100.0)
            line.price_subtotal = subtotal
            line.price_tax = sum(
                subtotal * (tax.amount / 100.0) for tax in line.tax_ids
                if tax.amount_type == "percent")

    @api.onchange("product_id")
    def _onchange_product(self):
        if self.product_id:
            self.description = self.product_id.display_name
            self.price_unit = self.product_id.lst_price


class VenueMilestone(models.Model):
    _name = "venue.milestone"
    _description = "Payment Milestone"
    _order = "booking_id, due_date, id"

    booking_id = fields.Many2one(
        "venue.booking", required=True, ondelete="cascade")
    label = fields.Char(required=True)
    due_date = fields.Date(string="Due date")
    amount = fields.Monetary(
        currency_field="currency_id", required=True)
    currency_id = fields.Many2one(
        related="booking_id.currency_id", store=True, readonly=True)
    paid = fields.Boolean(default=False)
    paid_date = fields.Date(string="Paid on")
    reminder_sent = fields.Boolean(default=False, readonly=True, copy=False)


class VenueVendorLine(models.Model):
    _name = "venue.vendor.line"
    _description = "Event Vendor"
    _order = "booking_id, arrival, id"

    booking_id = fields.Many2one(
        "venue.booking", required=True, ondelete="cascade")
    vendor_type = fields.Selection(
        [("caterer", "Caterer"), ("dj", "DJ / band"),
         ("photographer", "Photographer"), ("florist", "Florist"),
         ("decor", "Decoration"), ("other", "Other")],
        default="other", required=True)
    name = fields.Char(required=True)
    contact = fields.Char(string="Contact (phone/email)")
    arrival = fields.Datetime(string="Arrival")
    departure = fields.Datetime(string="Departure")
    notes = fields.Char()

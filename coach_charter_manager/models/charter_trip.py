# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

TRIP_STATES = [
    ("draft", "Quote"),
    ("confirmed", "Confirmed"),
    ("in_progress", "On trip"),
    ("completed", "Completed"),
    ("invoiced", "Invoiced"),
    ("cancelled", "Cancelled"),
]


class CharterTrip(models.Model):
    _name = "charter.trip"
    _description = "Charter Trip"
    _order = "date_start, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(
        default=lambda self: _("New"), copy=False, readonly=True, index=True)
    trip_title = fields.Char(
        string="Trip title", help="e.g. School museum day, Airport transfers")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    state = fields.Selection(
        TRIP_STATES, default="draft", required=True, tracking=True)
    trip_type = fields.Selection(
        [("school", "School trip"), ("corporate", "Corporate"),
         ("wedding_group", "Wedding group"), ("airport", "Airport transfer"),
         ("tour", "Tour"), ("private", "Private hire")],
        default="private", required=True)

    customer_id = fields.Many2one(
        "res.partner", string="Customer", required=True,
        domain="[('customer_rank', '>', 0)]", tracking=True)
    vehicle_id = fields.Many2one(
        "charter.vehicle", string="Vehicle", required=True, tracking=True)
    driver_id = fields.Many2one(
        "charter.driver", string="Driver")

    pickup_address = fields.Char(string="Pickup address", required=True)
    dropoff_address = fields.Char(string="Drop-off address", required=True)
    date_start = fields.Datetime(
        string="Pickup at", required=True,
        default=lambda self: (fields.Datetime.now() + timedelta(days=7)).replace(
            hour=8, minute=0, second=0, microsecond=0))
    date_end = fields.Datetime(
        string="Expected back at", required=True,
        default=lambda self: (fields.Datetime.now() + timedelta(days=7)).replace(
            hour=18, minute=0, second=0, microsecond=0))
    passengers = fields.Integer(string="Passengers", default=20, required=True)
    estimated_km = fields.Integer(string="Estimated kilometres", default=100)
    estimated_hours = fields.Float(
        compute="_compute_hours", store=True, string="Estimated hours")

    rate_per_km = fields.Float(string="Rate per km", default=1.4)
    rate_per_hour = fields.Float(string="Rate per hour", default=45.0)
    mileage_out = fields.Integer(string="Mileage at pickup (km)")
    mileage_in = fields.Integer(string="Mileage at return (km)")
    actual_km = fields.Integer(
        compute="_compute_actual_km", store=True, string="Actual kilometres")
    actual_hours = fields.Float(
        string="Actual service hours",
        help="Real service hours entered by dispatch at trip end.")
    actual_start = fields.Datetime(string="Trip started on", readonly=True)
    actual_end = fields.Datetime(string="Trip ended on", readonly=True)

    line_ids = fields.One2many(
        "charter.trip.line", "trip_id", string="Extras and charges")
    leg_ids = fields.One2many(
        "charter.leg", "trip_id", string="Itinerary")

    amount_trip = fields.Monetary(
        compute="_compute_amounts", store=True, string="Trip price",
        currency_field="currency_id")
    amount_extras = fields.Monetary(
        compute="_compute_amounts", store=True, string="Extras & charges")
    amount_tax = fields.Monetary(
        compute="_compute_amounts", store=True, string="Taxes")
    amount_total = fields.Monetary(
        compute="_compute_amounts", store=True, string="Total")

    deposit_amount = fields.Monetary(
        string="Deposit required", currency_field="currency_id", default=0.0)
    deposit_received = fields.Boolean(string="Deposit received")

    notes = fields.Text(string="Dispatch notes")

    invoice_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False)
    invoice_count = fields.Integer(compute="_compute_invoice_count")

    reminder_sent = fields.Boolean(readonly=True, copy=False)
    quote_reminder_sent = fields.Boolean(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "charter.trip") or _("New")
        return super().create(vals_list)

    @api.depends("date_start", "date_end")
    def _compute_hours(self):
        for trip in self:
            if trip.date_start and trip.date_end:
                trip.estimated_hours = max(
                    0.0, (trip.date_end - trip.date_start).total_seconds() / 3600.0)
            else:
                trip.estimated_hours = 0.0

    @api.depends("mileage_out", "mileage_in")
    def _compute_actual_km(self):
        for trip in self:
            if trip.mileage_out and trip.mileage_in:
                trip.actual_km = max(0, trip.mileage_in - trip.mileage_out)
            else:
                trip.actual_km = 0

    @api.depends("estimated_km", "estimated_hours", "actual_km",
                 "actual_hours", "rate_per_km", "rate_per_hour",
                 "line_ids.price_subtotal", "line_ids.price_tax")
    def _compute_amounts(self):
        for trip in self:
            km = trip.actual_km or trip.estimated_km or 0
            hours = trip.actual_hours or trip.estimated_hours or 0.0
            trip.amount_trip = km * (trip.rate_per_km or 0.0) \
                + hours * (trip.rate_per_hour or 0.0)
            trip.amount_extras = sum(trip.line_ids.mapped("price_subtotal"))
            trip.amount_tax = sum(trip.line_ids.mapped("price_tax"))
            trip.amount_total = trip.amount_trip + trip.amount_extras \
                + trip.amount_tax

    def _compute_invoice_count(self):
        for trip in self:
            trip.invoice_count = 1 if trip.invoice_id else 0

    @api.onchange("vehicle_id")
    def _onchange_vehicle(self):
        if self.vehicle_id:
            self.rate_per_km = self.vehicle_id.rate_per_km
            self.rate_per_hour = self.vehicle_id.rate_per_hour

    @api.constrains("date_start", "date_end", "vehicle_id", "driver_id",
                    "state", "passengers")
    def _check_dates_capacity_overlap(self):
        for trip in self:
            if trip.state == "cancelled":
                continue
            if (trip.date_start and trip.date_end
                    and trip.date_end <= trip.date_start):
                raise ValidationError(
                    _("The expected return must be after the pickup."))
            if (trip.passengers and trip.vehicle_id
                    and trip.passengers > (trip.vehicle_id.seats or 0)):
                raise ValidationError(_(
                    "%s passengers do not fit in %s (%s seats).") % (
                        trip.passengers, trip.vehicle_id.plate,
                        trip.vehicle_id.seats))
            if not (trip.date_start and trip.date_end):
                continue
            if trip.vehicle_id:
                others = self.search([
                    ("vehicle_id", "=", trip.vehicle_id.id),
                    ("id", "!=", trip.id),
                    ("state", "!=", "cancelled"),
                    ("date_start", "<", trip.date_end),
                    ("date_end", ">", trip.date_start),
                ])
                if others:
                    raise ValidationError(_(
                        "Vehicle %s is already booked by trip '%s' over "
                        "this period.") % (
                            trip.vehicle_id.plate, others[0].name))
            if trip.driver_id:
                others = self.search([
                    ("driver_id", "=", trip.driver_id.id),
                    ("id", "!=", trip.id),
                    ("state", "!=", "cancelled"),
                    ("date_start", "<", trip.date_end),
                    ("date_end", ">", trip.date_start),
                ])
                if others:
                    raise ValidationError(_(
                        "Driver %s is already assigned to trip '%s' over "
                        "this period.") % (
                            trip.driver_id.name, others[0].name))

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_confirm(self):
        for trip in self:
            if trip.state != "draft":
                raise UserError(_("Only a quote can be confirmed."))
            if not trip.driver_id:
                raise UserError(_("Assign a driver before confirming."))
            if (trip.driver_id.licence_expiry
                    and trip.driver_id.licence_expiry < trip.date_start.date()):
                raise UserError(_(
                    "Driver licence expires on %s, before this trip.")
                    % trip.driver_id.licence_expiry)
            if trip.deposit_amount and not trip.deposit_received:
                raise UserError(_(
                    "Record the deposit before confirming this trip."))
            trip.write({
                "state": "confirmed",
                "quote_reminder_sent": False,
            })
        return True

    def action_start_trip(self):
        for trip in self:
            if trip.state != "confirmed":
                raise UserError(_("Confirm the trip before departure."))
            if not trip.mileage_out:
                trip.mileage_out = trip.vehicle_id.mileage or 0
            trip.write({
                "state": "in_progress",
                "actual_start": fields.Datetime.now(),
            })
            trip.vehicle_id.status = "on_trip"
        return True

    def action_complete(self):
        for trip in self:
            if trip.state != "in_progress":
                raise UserError(_("Only a trip in progress can be completed."))
            if not trip.mileage_in:
                raise UserError(_(
                    "Enter the return mileage before closing the trip."))
            if trip.mileage_out and trip.mileage_in < trip.mileage_out:
                raise UserError(_(
                    "Return mileage cannot be lower than pickup mileage."))
            if not trip.actual_hours:
                raise UserError(_(
                    "Enter the actual service hours before closing."))
            trip.write({
                "state": "completed",
                "actual_end": fields.Datetime.now(),
            })
            trip.vehicle_id.write({
                "status": "available",
                "mileage": trip.mileage_in,
            })
        return True

    def action_create_invoice(self):
        for trip in self:
            if trip.invoice_id:
                raise UserError(_("An invoice already exists for this trip."))
            if trip.state not in ("completed", "invoiced"):
                raise UserError(_("Complete the trip before invoicing."))
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", trip.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_("No sales journal found for this company."))
            km = trip.actual_km or trip.estimated_km or 0
            hours = trip.actual_hours or trip.estimated_hours or 0.0
            lines = []
            if km:
                lines.append((0, 0, {
                    "name": _("Charter trip %s - kilometres") % trip.vehicle_id.plate,
                    "quantity": float(km),
                    "price_unit": trip.rate_per_km or 0.0,
                }))
            if hours:
                lines.append((0, 0, {
                    "name": _("Charter trip %s - service hours") % trip.vehicle_id.plate,
                    "quantity": float(hours),
                    "price_unit": trip.rate_per_hour or 0.0,
                }))
            for line in trip.line_ids:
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
                "partner_id": trip.customer_id.id,
                "journal_id": journal.id,
                "company_id": trip.company_id.id,
                "invoice_date": fields.Date.context_today(trip),
                "invoice_origin": trip.name,
                "invoice_line_ids": lines,
            })
            trip.write({"invoice_id": invoice.id, "state": "invoiced"})
        return True

    def action_cancel(self):
        for trip in self:
            if trip.invoice_id:
                raise UserError(_("Cancel the invoice before cancelling."))
            if trip.state == "in_progress":
                raise UserError(_(
                    "A trip in progress cannot be cancelled. "
                    "Complete it first."))
            trip.state = "cancelled"
            if trip.vehicle_id.status == "on_trip":
                trip.vehicle_id.status = "available"
        return True

    def action_reset_draft(self):
        for trip in self:
            if trip.invoice_id or trip.state == "in_progress":
                raise UserError(_("This trip can no longer be reset."))
            trip.write({"state": "draft", "reminder_sent": False,
                        "quote_reminder_sent": False})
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
    # Reminders
    # ------------------------------------------------------------------
    @api.model
    def _send_mail(self, trip, email, subject, body):
        if not email:
            return False
        return self.env["mail.mail"].create({
            "subject": subject,
            "body_html": body,
            "email_to": email,
            "model": "charter.trip",
            "res_id": trip.id,
        }).send()

    @api.model
    def cron_trip_reminders(self):
        tomorrow = fields.Date.context_today(self) + timedelta(days=1)
        trips = self.search([
            ("state", "=", "confirmed"),
            ("reminder_sent", "=", False),
            ("date_start", ">=", fields.Datetime.to_string(tomorrow)),
            ("date_start", "<",
             fields.Datetime.to_string(tomorrow + timedelta(days=1))),
        ])
        for trip in trips:
            self._send_mail(
                trip, trip.customer_id.email,
                _("Tomorrow: your trip %s") % trip.vehicle_id.plate,
                _("<p>Hello,</p><p>Your charter trip <b>%(title)s</b> "
                  "starts tomorrow at <b>%(when)s</b> from %(pickup)s.</p>",
                  title=trip.trip_title or trip.name,
                  when=trip.date_start, pickup=trip.pickup_address))
            if trip.driver_id:
                self._send_mail(
                    trip, trip.driver_id.email,
                    _("Tomorrow: trip %s assigned to you") % trip.name,
                    _("<p>Tomorrow's trip <b>%(title)s</b> starts at "
                      "<b>%(when)s</b> from %(pickup)s with vehicle "
                      "<b>%(plate)s</b>.</p>",
                      title=trip.trip_title or trip.name,
                      when=trip.date_start, pickup=trip.pickup_address,
                      plate=trip.vehicle_id.plate or ""))
            trip.reminder_sent = True
        return True

    @api.model
    def cron_quote_followups(self):
        limit = fields.Datetime.now() - timedelta(days=3)
        trips = self.search([
            ("state", "=", "draft"),
            ("quote_reminder_sent", "=", False),
            ("create_date", "<=", limit),
        ])
        for trip in trips:
            self._send_mail(
                trip, trip.customer_id.email,
                _("Your quote %s is waiting") % trip.name,
                _("<p>Hello,</p><p>Our quote <b>%(name)s</b> from "
                  "%(pickup)s for %(passengers)s passengers is still "
                  "open. Reply to this email to confirm it.</p>",
                  name=trip.name, pickup=trip.pickup_address,
                  passengers=trip.passengers))
            trip.quote_reminder_sent = True
        return True


class CharterTripLine(models.Model):
    _name = "charter.trip.line"
    _description = "Trip Extra or Charge Line"
    _order = "trip_id, line_type, id"

    trip_id = fields.Many2one(
        "charter.trip", required=True, ondelete="cascade")
    line_type = fields.Selection(
        [("extra", "Extra"), ("toll_parking", "Tolls & parking"),
         ("waiting", "Waiting time"), ("overnight", "Driver overnight"),
         ("damage", "Damage / cleaning"), ("charge", "Charge")],
        default="extra", required=True)
    product_id = fields.Many2one("product.product", string="Product")
    description = fields.Char(required=True)
    quantity = fields.Float(default=1.0, required=True)
    price_unit = fields.Float(required=True)
    discount = fields.Float(string="Discount (%)")
    tax_ids = fields.Many2many("account.tax", string="Taxes")
    currency_id = fields.Many2one(
        related="trip_id.currency_id", store=True, readonly=True)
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


class CharterLeg(models.Model):
    _name = "charter.leg"
    _description = "Trip Itinerary Leg"
    _order = "trip_id, planned_time, id"

    trip_id = fields.Many2one(
        "charter.trip", required=True, ondelete="cascade")
    planned_time = fields.Datetime(string="Planned time")
    description = fields.Char(
        required=True, help="Stop name / address and what happens there")
    notes = fields.Char()

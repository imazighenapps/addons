# -*- coding: utf-8 -*-
import math
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

RENTAL_STATES = [
    ("draft", "Hold"),
    ("confirmed", "Confirmed"),
    ("handed_over", "Rented out"),
    ("returned", "Returned"),
    ("invoiced", "Invoiced"),
    ("cancelled", "Cancelled"),
]


class CamperRental(models.Model):
    _name = "camper.rental"
    _description = "Camper Rental Contract"
    _order = "date_pickup, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(
        default=lambda self: _("New"), copy=False, readonly=True, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    state = fields.Selection(
        RENTAL_STATES, default="draft", required=True, tracking=True)

    vehicle_id = fields.Many2one(
        "camper.vehicle", string="Vehicle", required=True, tracking=True)
    customer_id = fields.Many2one(
        "res.partner", string="Driver / Customer", required=True,
        domain="[('customer_rank', '>', 0)]", tracking=True)
    additional_driver = fields.Char(string="Additional driver name")
    license_number = fields.Char(string="Driver licence number")
    license_expiry = fields.Date(string="Driver licence expiry")

    date_pickup = fields.Datetime(
        string="Pickup (planned)", required=True,
        default=lambda self: fields.Datetime.now() + timedelta(days=7))
    date_return = fields.Datetime(
        string="Return (planned)", required=True,
        default=lambda self: fields.Datetime.now() + timedelta(days=10))
    rental_days = fields.Float(
        string="Rental days", compute="_compute_days", store=True)
    hold_expiry = fields.Datetime(
        string="Hold expires on",
        default=lambda self: fields.Datetime.now() + timedelta(days=7))

    daily_rate = fields.Monetary(
        string="Daily rate applied", currency_field="currency_id")
    weekly_rate = fields.Monetary(
        string="Weekly rate applied", currency_field="currency_id")
    base_amount = fields.Monetary(
        string="Base rental amount", currency_field="currency_id",
        help="Days/weeks price before extras, computed from the vehicle "
             "rates. Edit it to apply a manual discount.")
    included_km = fields.Integer(string="Kilometres included", default=1000)
    price_extra_km = fields.Float(
        string="Price per extra km", default=0.25)

    mileage_out = fields.Integer(string="Mileage at handover (km)")
    mileage_in = fields.Integer(string="Mileage at return (km)")
    km_used = fields.Integer(
        string="Kilometres used", compute="_compute_km", store=True)
    km_overage_qty = fields.Integer(
        string="Extra kilometres", compute="_compute_km", store=True)
    fuel_out = fields.Selection(
        [("0", "Empty"), ("25", "1/4"), ("50", "1/2"), ("75", "3/4"),
         ("100", "Full")], default="100", string="Fuel at handover")
    fuel_in = fields.Selection(
        [("0", "Empty"), ("25", "1/4"), ("50", "1/2"), ("75", "3/4"),
         ("100", "Full")], string="Fuel at return")
    actual_pickup = fields.Datetime(string="Handed over on", readonly=True)
    actual_return = fields.Datetime(string="Returned on", readonly=True)

    deposit_amount = fields.Monetary(
        string="Security deposit", currency_field="currency_id",
        default=500.0)
    deposit_received = fields.Boolean(string="Deposit received")
    deposit_deducted = fields.Monetary(
        string="Deposit deducted", currency_field="currency_id", default=0.0)
    deposit_released = fields.Boolean(string="Deposit released")

    handover_line_ids = fields.One2many(
        "camper.checklist.line", "rental_handover_id",
        string="Handover inventory")
    return_line_ids = fields.One2many(
        "camper.checklist.line", "rental_return_id",
        string="Return inventory")
    handover_progress = fields.Float(
        string="Handover progress (%)",
        compute="_compute_progress")
    return_progress = fields.Float(
        string="Return progress (%)", compute="_compute_progress")

    line_ids = fields.One2many(
        "camper.rental.line", "rental_id", string="Extras and charges")

    amount_extras = fields.Monetary(
        compute="_compute_amounts", store=True, string="Extras & charges")
    amount_untaxed = fields.Monetary(
        compute="_compute_amounts", store=True, string="Untaxed")
    amount_tax = fields.Monetary(
        compute="_compute_amounts", store=True, string="Taxes")
    amount_total = fields.Monetary(
        compute="_compute_amounts", store=True, string="Total")

    photo_ids = fields.Many2many(
        "ir.attachment", string="Vehicle Photos",
        relation="camper_rental_photo_rel", column1="rental_id",
        column2="attachment_id")
    handover_notes = fields.Text(string="Handover notes")
    return_notes = fields.Text(string="Return notes")
    damage_notes = fields.Text(string="Damage reported at return")

    invoice_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False)
    invoice_count = fields.Integer(compute="_compute_invoice_count")

    pickup_reminder_sent = fields.Boolean(readonly=True, copy=False)
    return_reminder_sent = fields.Boolean(readonly=True, copy=False)
    overdue_alert_sent = fields.Boolean(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "camper.rental") or _("New")
        return super().create(vals_list)

    @api.depends("date_pickup", "date_return")
    def _compute_days(self):
        for rental in self:
            if rental.date_pickup and rental.date_return:
                delta = rental.date_return - rental.date_pickup
                rental.rental_days = math.ceil(delta.total_seconds() / 86400.0)
            else:
                rental.rental_days = 0.0

    @api.depends("mileage_out", "mileage_in", "included_km")
    def _compute_km(self):
        for rental in self:
            if rental.mileage_out and rental.mileage_in:
                used = rental.mileage_in - rental.mileage_out
                rental.km_used = max(0, used)
                rental.km_overage_qty = max(
                    0, used - (rental.included_km or 0))
            else:
                rental.km_used = 0
                rental.km_overage_qty = 0

    @api.depends("handover_line_ids.result", "return_line_ids.result")
    def _compute_progress(self):
        for rental in self:
            for source, target in (
                    (rental.handover_line_ids, "handover_progress"),
                    (rental.return_line_ids, "return_progress")):
                if not source:
                    rental[target] = 0.0
                else:
                    done = len(source.filtered(lambda l: l.result != "todo"))
                    rental[target] = 100.0 * done / len(source)

    @api.depends("base_amount", "line_ids.price_subtotal",
                 "line_ids.price_tax")
    def _compute_amounts(self):
        for rental in self:
            extras = sum(rental.line_ids.mapped("price_subtotal"))
            rental.amount_extras = extras
            rental.amount_untaxed = (rental.base_amount or 0.0) + extras
            rental.amount_tax = sum(rental.line_ids.mapped("price_tax"))
            rental.amount_total = rental.amount_untaxed + rental.amount_tax

    def _compute_invoice_count(self):
        for rental in self:
            rental.invoice_count = 1 if rental.invoice_id else 0

    @api.onchange("vehicle_id", "date_pickup", "date_return")
    def _onchange_pricing(self):
        for rental in self:
            if not rental.vehicle_id:
                continue
            vehicle = rental.vehicle_id
            rental.daily_rate = vehicle.daily_rate
            rental.weekly_rate = vehicle.weekly_rate
            if rental.date_pickup and rental.date_return:
                days = math.ceil(
                    (rental.date_return - rental.date_pickup).total_seconds()
                    / 86400.0)
                if days > 0:
                    weeks = int(days // 7)
                    rest = days % 7
                    if weeks and vehicle.weekly_rate:
                        rental.base_amount = (
                            weeks * vehicle.weekly_rate
                            + rest * vehicle.daily_rate)
                    else:
                        rental.base_amount = days * vehicle.daily_rate

    @api.constrains("vehicle_id", "date_pickup", "date_return", "state")
    def _check_vehicle_overlap(self):
        for rental in self:
            if rental.state == "cancelled":
                continue
            if not (rental.vehicle_id and rental.date_pickup
                    and rental.date_return):
                continue
            if rental.date_return <= rental.date_pickup:
                raise ValidationError(
                    _("The return date must be after the pickup date."))
            others = self.search([
                ("vehicle_id", "=", rental.vehicle_id.id),
                ("id", "!=", rental.id),
                ("state", "!=", "cancelled"),
                ("date_pickup", "<", rental.date_return),
                ("date_return", ">", rental.date_pickup),
            ])
            if others:
                raise ValidationError(
                    _("Vehicle %s is already booked by contract '%s' "
                      "over this period.")
                    % (rental.vehicle_id.plate, others[0].name))

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def _generate_checklist(self, field_name):
        items = self.env["camper.checklist.item"].search([])
        if not items:
            return
        for rental in self:
            if rental[field_name]:
                continue
            inverse = ("rental_handover_id" if field_name == "handover_line_ids"
                       else "rental_return_id")
            self.env["camper.checklist.line"].create([{
                inverse: rental.id,
                "item_id": item.id,
            } for item in items])

    def action_confirm(self):
        for rental in self:
            if rental.state != "draft":
                raise UserError(_("Only a hold can be confirmed."))
            rental.write({"state": "confirmed", "hold_expiry": False})
        return True

    def action_handover(self):
        today = fields.Date.context_today(self)
        for rental in self:
            if rental.state != "confirmed":
                raise UserError(_(
                    "Confirm the contract before handing the vehicle over."))
            if rental.license_expiry and rental.license_expiry < today:
                raise UserError(_(
                    "The driver licence expired on %s. Handover is "
                    "blocked.") % rental.license_expiry)
            if not rental.deposit_received:
                raise UserError(_(
                    "Record the security deposit before handover."))
            if not rental.mileage_out:
                rental.mileage_out = rental.vehicle_id.mileage or 0
            rental._generate_checklist("handover_line_ids")
            rental.write({
                "state": "handed_over",
                "actual_pickup": fields.Datetime.now(),
            })
            rental.vehicle_id.write({
                "status": "rented",
                "mileage": rental.mileage_out,
            })
        return True

    def action_return(self):
        for rental in self:
            if rental.state != "handed_over":
                raise UserError(_("Only a rented-out vehicle can be returned."))
            if not rental.mileage_in:
                raise UserError(_(
                    "Enter the return mileage before closing the rental."))
            if rental.mileage_in < (rental.mileage_out or 0):
                raise UserError(_(
                    "Return mileage cannot be lower than handover mileage."))
            rental._generate_checklist("return_line_ids")
            if (rental.km_overage_qty > 0
                    and not rental.line_ids.filtered(
                        lambda l: l.line_type == "km_overage")):
                self.env["camper.rental.line"].create({
                    "rental_id": rental.id,
                    "line_type": "km_overage",
                    "description": _("Extra kilometres (%s km)")
                    % rental.km_overage_qty,
                    "quantity": rental.km_overage_qty,
                    "price_unit": rental.price_extra_km or 0.0,
                })
            rental.write({
                "state": "returned",
                "actual_return": fields.Datetime.now(),
            })
            rental.vehicle_id.write({
                "status": "cleaning",
                "mileage": rental.mileage_in,
            })
        return True

    def action_cleaning_done(self):
        for rental in self:
            if rental.vehicle_id.status == "cleaning":
                rental.vehicle_id.status = "available"
        return True

    def action_create_invoice(self):
        for rental in self:
            if rental.invoice_id:
                raise UserError(_("An invoice already exists for this contract."))
            if rental.state not in ("returned", "invoiced"):
                raise UserError(_(
                    "The vehicle must be returned before invoicing."))
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", rental.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_("No sales journal found for this company."))
            lines = [(0, 0, {
                "name": _("Camper rental %s (%s days)") % (
                    rental.vehicle_id.plate, int(rental.rental_days or 0)),
                "quantity": 1.0,
                "price_unit": rental.base_amount or 0.0,
            })]
            for line in rental.line_ids:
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
                "partner_id": rental.customer_id.id,
                "journal_id": journal.id,
                "company_id": rental.company_id.id,
                "invoice_date": fields.Date.context_today(rental),
                "invoice_origin": rental.name,
                "invoice_line_ids": lines,
            })
            rental.write({"invoice_id": invoice.id, "state": "invoiced"})
        return True

    def action_cancel(self):
        for rental in self:
            if rental.state == "invoiced":
                raise UserError(_("Cancel the invoice before cancelling."))
            if rental.state == "handed_over":
                raise UserError(_(
                    "A rented-out vehicle cannot be cancelled. "
                    "Record its return first."))
            rental.state = "cancelled"
        return True

    def action_reset_draft(self):
        for rental in self:
            if rental.invoice_id or rental.state == "handed_over":
                raise UserError(_("This contract can no longer be reset."))
            rental.write({
                "state": "draft",
                "hold_expiry": fields.Datetime.now() + timedelta(days=7),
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
    def _send_mail(self, rental, subject, body):
        partner = rental.customer_id
        if not partner or not partner.email:
            return False
        return self.env["mail.mail"].create({
            "subject": subject,
            "body_html": body,
            "email_to": partner.email,
            "model": "camper.rental",
            "res_id": rental.id,
        }).send()

    @api.model
    def cron_expire_holds(self):
        now = fields.Datetime.now()
        holds = self.search([
            ("state", "=", "draft"),
            ("hold_expiry", "!=", False),
            ("hold_expiry", "<=", now),
        ])
        for rental in holds:
            rental.write({"state": "cancelled"})
            rental.message_post(body=_(
                "Hold expired automatically and the contract was cancelled."))
        return True

    @api.model
    def cron_pickup_reminders(self):
        tomorrow = fields.Date.context_today(self) + timedelta(days=1)
        rentals = self.search([
            ("state", "=", "confirmed"),
            ("pickup_reminder_sent", "=", False),
            ("date_pickup", ">=", fields.Datetime.to_string(tomorrow)),
            ("date_pickup", "<",
             fields.Datetime.to_string(tomorrow + timedelta(days=1))),
        ])
        for rental in rentals:
            self._send_mail(
                rental,
                _("Pickup tomorrow: your camper %s") % rental.vehicle_id.plate,
                _("<p>Hello %(customer)s,</p><p>Your camper <b>%(plate)s</b> "
                  "is booked for pickup on <b>%(date)s</b>.</p>"
                  "<p>Please bring your driver licence and the deposit.</p>",
                  customer=rental.customer_id.name or "",
                  plate=rental.vehicle_id.plate or "",
                  date=rental.date_pickup))
            rental.pickup_reminder_sent = True
        return True

    @api.model
    def cron_return_reminders(self):
        tomorrow = fields.Date.context_today(self) + timedelta(days=1)
        rentals = self.search([
            ("state", "=", "handed_over"),
            ("return_reminder_sent", "=", False),
            ("date_return", ">=", fields.Datetime.to_string(tomorrow)),
            ("date_return", "<",
             fields.Datetime.to_string(tomorrow + timedelta(days=1))),
        ])
        for rental in rentals:
            self._send_mail(
                rental,
                _("Return tomorrow: camper %s") % rental.vehicle_id.plate,
                _("<p>Hello %(customer)s,</p><p>Please return camper "
                  "<b>%(plate)s</b> on <b>%(date)s</b> with a full fuel "
                  "tank if agreed.</p>",
                  customer=rental.customer_id.name or "",
                  plate=rental.vehicle_id.plate or "",
                  date=rental.date_return))
            rental.return_reminder_sent = True
        return True

    @api.model
    def cron_overdue_alerts(self):
        now = fields.Datetime.now()
        rentals = self.search([
            ("state", "=", "handed_over"),
            ("overdue_alert_sent", "=", False),
            ("date_return", "<", now),
        ])
        for rental in rentals:
            self._send_mail(
                rental,
                _("Overdue return: camper %s") % rental.vehicle_id.plate,
                _("<p>Hello %(customer)s,</p><p>Camper <b>%(plate)s</b> was "
                  "due back on <b>%(date)s</b> and has not been returned.</p>"
                  "<p>Please contact us immediately.</p>",
                  customer=rental.customer_id.name or "",
                  plate=rental.vehicle_id.plate or "",
                  date=rental.date_return))
            rental.overdue_alert_sent = True
        return True


class CamperRentalLine(models.Model):
    _name = "camper.rental.line"
    _description = "Rental Extra or Charge Line"
    _order = "rental_id, line_type, id"

    rental_id = fields.Many2one(
        "camper.rental", required=True, ondelete="cascade")
    line_type = fields.Selection(
        [("extra", "Extra"), ("km_overage", "Extra km"),
         ("fuel", "Fuel"), ("damage", "Damage"),
         ("cleaning", "Cleaning"), ("charge", "Charge")],
        default="extra", required=True)
    product_id = fields.Many2one("product.product", string="Product")
    description = fields.Char(required=True)
    quantity = fields.Float(default=1.0, required=True)
    price_unit = fields.Float(required=True)
    discount = fields.Float(string="Discount (%)")
    tax_ids = fields.Many2many("account.tax", string="Taxes")
    currency_id = fields.Many2one(
        related="rental_id.currency_id", store=True, readonly=True)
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


class CamperChecklistLine(models.Model):
    _name = "camper.checklist.line"
    _description = "Handover Inventory Line"
    _order = "rental_handover_id, rental_return_id, item_id"

    rental_handover_id = fields.Many2one(
        "camper.rental", ondelete="cascade", string="Handover contract")
    rental_return_id = fields.Many2one(
        "camper.rental", ondelete="cascade", string="Return contract")
    item_id = fields.Many2one(
        "camper.checklist.item", required=True, string="Check point")
    category = fields.Selection(related="item_id.category", store=True)
    result = fields.Selection(
        [("todo", "To check"), ("ok", "OK"), ("attention", "Attention"),
         ("urgent", "Problem")],
        default="todo", required=True)
    notes = fields.Char()

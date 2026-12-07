# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

ORDER_STATES = [
    ("draft", "Checked in"),
    ("inspection", "Inspection"),
    ("estimate", "Estimate sent"),
    ("approved", "Approved"),
    ("repair", "In repair"),
    ("quality", "Quality check"),
    ("ready", "Ready for delivery"),
    ("delivered", "Delivered"),
    ("invoiced", "Invoiced"),
    ("cancelled", "Cancelled"),
]


class GarageRepairOrder(models.Model):
    _name = "garage.repair.order"
    _description = "Repair Order"
    _order = "date_checkin desc, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(
        default=lambda self: _("New"), copy=False, readonly=True, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    state = fields.Selection(
        ORDER_STATES, default="draft", required=True, tracking=True)
    priority = fields.Selection(
        [("0", "Normal"), ("1", "Urgent")], default="0", string="Priority")

    vehicle_id = fields.Many2one(
        "garage.vehicle", string="Vehicle", required=True, tracking=True)
    customer_id = fields.Many2one(
        related="vehicle_id.customer_id", store=True, readonly=True)
    plate = fields.Char(related="vehicle_id.plate", store=True)
    make = fields.Char(related="vehicle_id.make", store=True)
    model = fields.Char(related="vehicle_id.model", store=True)
    service_type_id = fields.Many2one("garage.service.type", string="Main Service")

    date_checkin = fields.Datetime(
        string="Check-in", default=fields.Datetime.now, required=True)
    mileage_in = fields.Integer(string="Mileage at check-in (km)")
    mileage_out = fields.Integer(string="Mileage at delivery (km)")
    fuel_level = fields.Selection(
        [("0", "Empty"), ("25", "1/4"), ("50", "1/2"), ("75", "3/4"),
         ("100", "Full")], default="50", string="Fuel level")
    keys_received = fields.Boolean(default=True, string="Keys received")
    belongings = fields.Char(string="Items left in vehicle")
    damage_notes = fields.Text(string="Visible damage at check-in")
    complaint = fields.Text(string="Customer complaint")
    diagnosis = fields.Text()
    photo_ids = fields.Many2many(
        "ir.attachment", string="Check-in Photos",
        relation="garage_order_photo_rel", column1="order_id",
        column2="attachment_id")

    bay_id = fields.Many2one("garage.bay", string="Workshop Bay")
    technician_id = fields.Many2one(
        "res.users", string="Technician",
        default=lambda self: self.env.user)

    inspection_ids = fields.One2many(
        "garage.inspection.line", "order_id", string="Multipoint Inspection")
    inspection_progress = fields.Float(
        string="Inspection progress (%)", compute="_compute_inspection_progress")
    line_ids = fields.One2many(
        "garage.order.line", "order_id", string="Estimate Lines")

    amount_labor = fields.Monetary(
        compute="_compute_amounts", store=True, string="Labour")
    amount_parts = fields.Monetary(
        compute="_compute_amounts", store=True, string="Parts")
    amount_untaxed = fields.Monetary(
        compute="_compute_amounts", store=True, string="Untaxed")
    amount_tax = fields.Monetary(
        compute="_compute_amounts", store=True, string="Taxes")
    amount_total = fields.Monetary(
        compute="_compute_amounts", store=True, string="Total")

    estimate_valid_until = fields.Date(
        string="Estimate valid until",
        default=lambda self: fields.Date.context_today(self) + timedelta(days=15))
    estimate_sent_date = fields.Datetime(string="Estimate sent on", readonly=True)
    approved_date = fields.Datetime(string="Approved on", readonly=True)
    approved_by = fields.Char(string="Approved by (customer)", readonly=True)
    reminder_sent = fields.Boolean(
        string="Estimate reminder sent", readonly=True, copy=False)

    repair_start = fields.Datetime(string="Repair started", readonly=True)
    repair_end = fields.Datetime(string="Repair finished", readonly=True)
    qc_done = fields.Boolean(string="Quality check passed")
    qc_notes = fields.Text(string="Quality check notes")
    ready_date = fields.Datetime(string="Ready for delivery", readonly=True)
    delivered_date = fields.Datetime(string="Delivered on", readonly=True)
    delivery_notes = fields.Text(string="Delivery notes")
    delivery_reminder_sent = fields.Boolean(readonly=True, copy=False)

    invoice_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False)
    invoice_count = fields.Integer(compute="_compute_invoice_count")
    duration_hours = fields.Float(
        string="Workshop duration (h)", compute="_compute_duration", store=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "garage.repair.order") or _("New")
        return super().create(vals_list)

    @api.depends("line_ids.price_subtotal", "line_ids.price_tax",
                 "line_ids.line_type")
    def _compute_amounts(self):
        for order in self:
            labor = sum(order.line_ids.filtered(
                lambda l: l.line_type == "labor").mapped("price_subtotal"))
            parts = sum(order.line_ids.filtered(
                lambda l: l.line_type == "part").mapped("price_subtotal"))
            order.amount_labor = labor
            order.amount_parts = parts
            order.amount_untaxed = sum(order.line_ids.mapped("price_subtotal"))
            order.amount_tax = sum(order.line_ids.mapped("price_tax"))
            order.amount_total = order.amount_untaxed + order.amount_tax

    @api.depends("inspection_ids.result")
    def _compute_inspection_progress(self):
        for order in self:
            lines = order.inspection_ids
            if not lines:
                order.inspection_progress = 0.0
            else:
                done = len(lines.filtered(lambda l: l.result != "todo"))
                order.inspection_progress = 100.0 * done / len(lines)

    @api.depends("repair_start", "repair_end")
    def _compute_duration(self):
        for order in self:
            if order.repair_start and order.repair_end:
                delta = order.repair_end - order.repair_start
                order.duration_hours = delta.total_seconds() / 3600.0
            else:
                order.duration_hours = 0.0

    def _compute_invoice_count(self):
        for order in self:
            order.invoice_count = 1 if order.invoice_id else 0

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_start_inspection(self):
        items = self.env["garage.checklist.item"].search([])
        for order in self:
            if not order.inspection_ids:
                self.env["garage.inspection.line"].create([{
                    "order_id": order.id,
                    "item_id": item.id,
                } for item in items])
            order.state = "inspection"
        return True

    def action_send_estimate(self):
        for order in self:
            if not order.line_ids:
                raise UserError(_(
                    "Add at least one labour or parts line before sending "
                    "the estimate."))
            order.write({
                "state": "estimate",
                "estimate_sent_date": fields.Datetime.now(),
                "reminder_sent": False,
            })
            order.message_post(body=_(
                "Estimate of %(total)s sent to the customer.",
                total=order.amount_total))
        return True

    def action_approve(self):
        for order in self:
            if order.state not in ("estimate", "approved"):
                raise UserError(_("Only a sent estimate can be approved."))
            order.write({
                "state": "approved",
                "approved_date": fields.Datetime.now(),
                "approved_by": order.approved_by or order.customer_id.name,
            })
        return True

    def action_start_repair(self):
        for order in self:
            if order.state not in ("approved", "repair"):
                raise UserError(_(
                    "The customer must approve the estimate before the "
                    "repair starts."))
            if not order.repair_start:
                order.repair_start = fields.Datetime.now()
            order.state = "repair"
        return True

    def action_quality_check(self):
        for order in self:
            if order.state != "repair":
                raise UserError(_("Only a repair in progress can be checked."))
            order.write({
                "state": "quality",
                "repair_end": fields.Datetime.now(),
            })
        return True

    def action_mark_ready(self):
        for order in self:
            if order.state != "quality":
                raise UserError(_("Run the quality check first."))
            if not order.qc_done:
                raise UserError(_(
                    "Tick 'Quality check passed' before marking the vehicle "
                    "ready for delivery."))
            order.write({
                "state": "ready",
                "ready_date": fields.Datetime.now(),
                "delivery_reminder_sent": False,
            })
        return True

    def action_deliver(self):
        for order in self:
            if order.state != "ready":
                raise UserError(_("Only a vehicle ready for delivery can be delivered."))
            vals = {
                "state": "delivered",
                "delivered_date": fields.Datetime.now(),
            }
            if order.mileage_out and order.vehicle_id:
                vals_vehicle = {"mileage": order.mileage_out}
                order.vehicle_id.write(vals_vehicle)
            order.write(vals)
        return True

    def action_create_invoice(self):
        for order in self:
            if order.invoice_id:
                raise UserError(_("An invoice already exists for this order."))
            if not order.line_ids:
                raise UserError(_("Nothing to invoice on this order."))
            if order.state in ("draft", "inspection", "estimate", "cancelled"):
                raise UserError(_(
                    "The repair must be approved before invoicing."))
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", order.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_("No sales journal found for this company."))
            invoice_lines = []
            for line in order.line_ids:
                invoice_lines.append((0, 0, {
                    "name": line.description or line.product_id.display_name,
                    "quantity": line.quantity,
                    "price_unit": line.price_unit,
                    "discount": line.discount,
                    "tax_ids": [(6, 0, line.tax_ids.ids)],
                    "product_id": line.product_id.id or False,
                }))
            invoice = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": order.customer_id.id,
                "journal_id": journal.id,
                "company_id": order.company_id.id,
                "invoice_date": fields.Date.context_today(order),
                "invoice_origin": order.name,
                "invoice_line_ids": invoice_lines,
            })
            order.write({"invoice_id": invoice.id, "state": "invoiced"})
            if order.vehicle_id and order.mileage_out:
                order.vehicle_id.mileage = order.mileage_out
        return True

    def action_cancel(self):
        for order in self:
            if order.invoice_id:
                raise UserError(_(
                    "Cancel the invoice before cancelling this order."))
            order.state = "cancelled"
        return True

    def action_reset_draft(self):
        for order in self:
            if order.invoice_id:
                raise UserError(_("This order is already invoiced."))
            order.state = "draft"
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
    def _send_mail(self, order, subject, body):
        partner = order.customer_id
        if not partner or not partner.email:
            return False
        return self.env["mail.mail"].create({
            "subject": subject,
            "body_html": body,
            "email_to": partner.email,
            "model": "garage.repair.order",
            "res_id": order.id,
        }).send()

    @api.model
    def cron_estimate_followup(self):
        limit = fields.Datetime.now() - timedelta(days=2)
        orders = self.search([
            ("state", "=", "estimate"),
            ("estimate_sent_date", "<=", limit),
            ("reminder_sent", "=", False),
        ])
        for order in orders:
            self._send_mail(
                order,
                _("Reminder: estimate %s for your vehicle %s") % (
                    order.name, order.plate),
                _("<p>Hello %(customer)s,</p><p>Our estimate <b>%(order)s</b> "
                  "for your vehicle <b>%(plate)s</b> is waiting for your "
                  "approval (total %(total)s %(currency)s).</p>"
                  "<p>Reply to this email or call us to approve it.</p>",
                  customer=order.customer_id.name or "",
                  order=order.name, plate=order.plate or "",
                  total="%.2f" % order.amount_total,
                  currency=order.currency_id.name or ""))
            order.reminder_sent = True
        return True

    @api.model
    def cron_delivery_followup(self):
        limit = fields.Datetime.now() - timedelta(days=2)
        orders = self.search([
            ("state", "=", "ready"),
            ("ready_date", "<=", limit),
            ("delivery_reminder_sent", "=", False),
        ])
        for order in orders:
            self._send_mail(
                order,
                _("Your vehicle %s is ready for collection") % order.plate,
                _("<p>Hello %(customer)s,</p><p>Your vehicle <b>%(plate)s</b> "
                  "is ready for collection (order %(order)s).</p>",
                  customer=order.customer_id.name or "",
                  plate=order.plate or "", order=order.name))
            order.delivery_reminder_sent = True
        return True


class GarageOrderLine(models.Model):
    _name = "garage.order.line"
    _description = "Repair Order Line"
    _order = "order_id, line_type, id"

    order_id = fields.Many2one(
        "garage.repair.order", required=True, ondelete="cascade")
    line_type = fields.Selection(
        [("labor", "Labour"), ("part", "Part")],
        default="labor", required=True)
    service_type_id = fields.Many2one(
        "garage.service.type", string="Service")
    product_id = fields.Many2one("product.product", string="Part")
    description = fields.Char(required=True)
    quantity = fields.Float(default=1.0, required=True)
    price_unit = fields.Float(required=True)
    discount = fields.Float(string="Discount (%)")
    tax_ids = fields.Many2many("account.tax", string="Taxes")
    currency_id = fields.Many2one(
        related="order_id.currency_id", store=True, readonly=True)
    price_subtotal = fields.Monetary(
        compute="_compute_totals", store=True, string="Subtotal")
    price_tax = fields.Monetary(
        compute="_compute_totals", store=True, string="Taxes")

    @api.depends("quantity", "price_unit", "discount", "tax_ids")
    def _compute_totals(self):
        for line in self:
            subtotal = line.quantity * line.price_unit * (1 - (line.discount or 0.0) / 100.0)
            line.price_subtotal = subtotal
            line.price_tax = sum(
                subtotal * (tax.amount / 100.0) for tax in line.tax_ids
                if tax.amount_type == "percent")

    @api.onchange("service_type_id")
    def _onchange_service_type(self):
        if self.service_type_id:
            self.description = self.service_type_id.name
            self.price_unit = self.service_type_id.default_price

    @api.onchange("product_id")
    def _onchange_product(self):
        if self.product_id:
            self.description = self.product_id.display_name
            self.price_unit = self.product_id.lst_price


class GarageInspectionLine(models.Model):
    _name = "garage.inspection.line"
    _description = "Multipoint Inspection Line"
    _order = "order_id, item_id"

    order_id = fields.Many2one(
        "garage.repair.order", required=True, ondelete="cascade")
    item_id = fields.Many2one(
        "garage.checklist.item", required=True, string="Check point")
    category = fields.Selection(
        related="item_id.category", store=True)
    result = fields.Selection(
        [("todo", "To check"), ("ok", "OK"), ("attention", "Attention"),
         ("urgent", "Urgent / Replace")],
        default="todo", required=True)
    notes = fields.Char()

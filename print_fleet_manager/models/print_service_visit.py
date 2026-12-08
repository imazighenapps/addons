# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PrintServiceVisit(models.Model):
    _name = "print.service.visit"
    _description = "Print Service Visit"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "scheduled_date desc, id desc"

    name = fields.Char(string=_("Reference"), required=False, readonly=True,
                       copy=False, index=True,
                       help=_("Sequence PV/<year>/<number>, assigned on "
                              "creation when not provided."))
    device_id = fields.Many2one(
        "print.device", string=_("Device"), required=True,
        ondelete="restrict", index=True, tracking=True)
    site_id = fields.Many2one(
        "print.site", string=_("Site"), related="device_id.site_id",
        store=True, readonly=True)
    partner_id = fields.Many2one(
        "res.partner", string=_("Partner"), related="device_id.partner_id",
        store=True, readonly=True)
    technician_id = fields.Many2one(
        "res.users", string=_("Technician"), required=True,
        default=lambda self: self.env.user)
    visit_type = fields.Selection(
        [("breakdown", _("Breakdown")),
         ("preventive", _("Preventive Maintenance")),
         ("toner", _("Toner / Consumable")),
         ("other", _("Other"))],
        string=_("Visit Type"), required=True, default="breakdown",
        tracking=True)
    scheduled_date = fields.Datetime(string=_("Scheduled Date"))
    done_date = fields.Datetime(string=_("Done Date"), readonly=True,
                                copy=False)
    state = fields.Selection(
        [("draft", _("Draft")),
         ("in_progress", _("In Progress")),
         ("done", _("Done")),
         ("cancelled", _("Cancelled"))],
        string=_("State"), required=True, default="draft", index=True,
        tracking=True)
    problem_description = fields.Text(string=_("Problem Description"))
    resolution = fields.Text(
        string=_("Resolution"),
        help=_("Required to close the visit."))
    part_line_ids = fields.One2many(
        "print.service.part.line", "visit_id", string=_("Part Lines"))
    parts_total = fields.Monetary(
        string=_("Parts Total"), required=True, default=0.0,
        compute="_compute_parts_total", store=True,
        currency_field="currency_id")
    notes = fields.Text(string=_("Notes"))
    company_id = fields.Many2one(
        "res.company", string=_("Company"), required=True,
        default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(
        "res.currency", string=_("Currency"), related="company_id.currency_id",
        store=True, readonly=True)

    @api.depends("part_line_ids.subtotal")
    def _compute_parts_total(self):
        for visit in self:
            visit.parts_total = sum(visit.part_line_ids.mapped("subtotal"))

    @api.constrains("company_id", "device_id")
    def _check_company_device(self):
        for visit in self:
            if visit.device_id and \
                    visit.company_id != visit.device_id.company_id:
                raise ValidationError(_(
                    "The device of visit \"%s\" belongs to another company.")
                    % (visit.name or _("(new)")))

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name"):
                vals["name"] = Sequence.next_by_code("print.service.visit")
        return super().create(vals_list)

    def action_start(self):
        for visit in self:
            if visit.state != "draft":
                raise ValidationError(_(
                    "Only a draft visit can be started."))
            visit.write({"state": "in_progress"})
        return True

    def action_done(self):
        for visit in self:
            if visit.state not in ("draft", "in_progress"):
                raise ValidationError(_(
                    "Only a draft or in-progress visit can be closed."))
            if not (visit.resolution or "").strip():
                raise ValidationError(_(
                    "A resolution is required to close visit \"%s\".")
                    % (visit.name or _("(new)")))
            visit.write({
                "state": "done",
                "done_date": fields.Datetime.now(),
            })
        return True

    def action_cancel(self):
        for visit in self:
            if visit.state not in ("draft", "in_progress"):
                raise ValidationError(_(
                    "Only a draft or in-progress visit can be cancelled."))
            visit.write({"state": "cancelled"})
        return True


class PrintServicePartLine(models.Model):
    _name = "print.service.part.line"
    _description = "Print Service Part Line"
    _order = "id asc"

    visit_id = fields.Many2one(
        "print.service.visit", string=_("Service Visit"), required=True,
        ondelete="cascade", index=True)
    product_id = fields.Many2one(
        "product.product", string=_("Product"), ondelete="restrict",
        domain="[('type', 'in', ('product', 'consu', 'service'))]")
    description = fields.Char(string=_("Description"), required=True)
    quantity = fields.Float(string=_("Quantity"), required=True, default=1.0)
    unit_price = fields.Monetary(
        string=_("Unit Price"), required=True, default=0.0,
        currency_field="currency_id")
    subtotal = fields.Monetary(
        string=_("Subtotal"), required=True, default=0.0,
        compute="_compute_subtotal", store=True,
        currency_field="currency_id")
    company_id = fields.Many2one(
        "res.company", string=_("Company"), related="visit_id.company_id",
        store=True, readonly=True)
    currency_id = fields.Many2one(
        "res.currency", string=_("Currency"), related="company_id.currency_id",
        store=True, readonly=True)

    _sql_constraints = [
        ("print_part_line_quantity_positive",
         "CHECK(quantity > 0)",
         _("The quantity of a part line must be positive.")),
        ("print_part_line_price_non_negative",
         "CHECK(unit_price >= 0)",
         _("The unit price of a part line cannot be negative.")),
    ]

    @api.depends("quantity", "unit_price", "currency_id")
    def _compute_subtotal(self):
        for line in self:
            amount = line.quantity * line.unit_price
            line.subtotal = line.currency_id.round(amount) \
                if line.currency_id else round(amount, 2)

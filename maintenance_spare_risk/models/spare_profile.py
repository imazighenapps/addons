# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SpareRiskProfile(models.Model):
    _name = "spare.risk.profile"
    _description = "Spare Part Risk Profile"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "risk_level desc, name"

    name = fields.Char(compute="_compute_name", store=True, readonly=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        index=True, tracking=True)
    product_id = fields.Many2one(
        "product.product", string="Spare Part", required=True, tracking=True,
        domain="[('type', 'in', ['consu', 'product'])]")
    product_tmpl_id = fields.Many2one(
        related="product_id.product_tmpl_id", store=True, readonly=True)
    warehouse_id = fields.Many2one(
        "stock.warehouse", string="Warehouse", tracking=True,
        help="Warehouse used to evaluate stock availability. Leave empty for company-wide view.")
    location_id = fields.Many2one(
        "stock.location", string="Stock Location",
        domain="[('usage', '=', 'internal')]",
        help="Optional internal location for focused availability checks.")
    criticality = fields.Selection([
        ("1", "Low"),
        ("2", "Medium"),
        ("3", "High"),
        ("4", "Critical"),
    ], required=True, default="2", tracking=True)
    min_qty = fields.Float(string="Minimum Quantity", default=1.0, tracking=True)
    safety_qty = fields.Float(string="Safety Quantity", default=1.0, tracking=True)
    target_qty = fields.Float(string="Target Quantity", default=2.0, tracking=True)
    lead_time_days = fields.Integer(string="Lead Time (Days)", default=7, tracking=True)
    vendor_id = fields.Many2one(
        "res.partner", string="Preferred Supplier",
        domain="[('supplier_rank', '>', 0)]", tracking=True)
    alternative_vendor_ids = fields.One2many(
        "spare.vendor.option", "profile_id", string="Alternative Suppliers")
    equipment_link_ids = fields.One2many(
        "spare.equipment.link", "profile_id", string="Equipment Links")
    equipment_count = fields.Integer(compute="_compute_equipment_count")
    snapshot_ids = fields.One2many(
        "spare.risk.snapshot", "profile_id", string="Risk Snapshots")
    recommendation_ids = fields.One2many(
        "spare.recommendation", "profile_id", string="Recommendations")
    last_snapshot_id = fields.Many2one(
        "spare.risk.snapshot", compute="_compute_last_snapshot", store=False)
    risk_score = fields.Float(related="last_snapshot_id.risk_score", store=True, readonly=True)
    risk_level = fields.Selection(
        related="last_snapshot_id.risk_level", store=True, readonly=True)
    last_snapshot_date = fields.Datetime(
        related="last_snapshot_id.snapshot_date", store=True, readonly=True)
    note = fields.Text()

    _min_qty_positive = models.Constraint(
        "CHECK(min_qty >= 0)",
        "Minimum quantity cannot be negative.",
    )
    _safety_qty_positive = models.Constraint(
        "CHECK(safety_qty >= 0)",
        "Safety quantity cannot be negative.",
    )
    _target_qty_positive = models.Constraint(
        "CHECK(target_qty >= 0)",
        "Target quantity cannot be negative.",
    )
    _lead_time_positive = models.Constraint(
        "CHECK(lead_time_days >= 0)",
        "Lead time cannot be negative.",
    )

    @api.depends("product_id.display_name", "warehouse_id.name", "company_id.name")
    def _compute_name(self):
        for rec in self:
            parts = [rec.product_id.display_name or _("Spare Part")]
            if rec.warehouse_id:
                parts.append(rec.warehouse_id.name)
            rec.name = " / ".join(parts)

    @api.depends("equipment_link_ids")
    def _compute_equipment_count(self):
        for rec in self:
            rec.equipment_count = len(rec.equipment_link_ids)

    @api.depends("snapshot_ids.snapshot_date")
    def _compute_last_snapshot(self):
        for rec in self:
            rec.last_snapshot_id = rec.snapshot_ids[:1]

    @api.constrains("min_qty", "safety_qty", "target_qty")
    def _check_qty_chain(self):
        for rec in self:
            if rec.target_qty < rec.safety_qty:
                raise ValidationError(_("Target quantity must be greater than or equal to safety quantity."))
            if rec.safety_qty < rec.min_qty:
                raise ValidationError(_("Safety quantity must be greater than or equal to minimum quantity."))

    def action_open_equipment_links(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Equipment Links"),
            "res_model": "spare.equipment.link",
            "view_mode": "list,form",
            "domain": [("profile_id", "=", self.id)],
            "context": {"default_profile_id": self.id},
        }

    def action_open_snapshots(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Risk Snapshots"),
            "res_model": "spare.risk.snapshot",
            "view_mode": "list,form,pivot,graph",
            "domain": [("profile_id", "=", self.id)],
            "context": {"default_profile_id": self.id},
        }

    def action_compute_risk_snapshot(self):
        snapshot_model = self.env["spare.risk.snapshot"]
        for rec in self:
            snapshot_model.create_from_profile(rec)
        return True

    @api.model
    def _cron_compute_risk_snapshots(self):
        profiles = self.search([("active", "=", True)])
        profiles.action_compute_risk_snapshot()
        return True

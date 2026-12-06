# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SpareEquipmentLink(models.Model):
    _name = "spare.equipment.link"
    _description = "Spare Part Equipment Link"
    _inherit = ["mail.thread"]
    _order = "criticality desc, equipment_id"

    profile_id = fields.Many2one(
        "spare.risk.profile", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="profile_id.company_id", store=True, readonly=True)
    equipment_id = fields.Many2one(
        "maintenance.equipment", required=True, tracking=True, ondelete="restrict")
    product_id = fields.Many2one(related="profile_id.product_id", store=True, readonly=True)
    criticality = fields.Selection(
        related="profile_id.criticality", store=True, readonly=True)
    min_qty = fields.Float(string="Minimum Qty on Site", default=0.0, tracking=True)
    preferred_vendor_id = fields.Many2one(
        "res.partner", string="Preferred Supplier",
        domain="[('supplier_rank', '>', 0)]")
    is_alternative_available = fields.Boolean(
        string="Alternative Available", compute="_compute_alternative_available", store=True)
    note = fields.Text()

    _profile_equipment_unique = models.Constraint(
        "UNIQUE(profile_id, equipment_id)",
        "This spare part is already linked to this equipment.",
    )
    _min_qty_positive = models.Constraint(
        "CHECK(min_qty >= 0)",
        "Minimum quantity cannot be negative.",
    )

    @api.depends("profile_id.alternative_vendor_ids.active")
    def _compute_alternative_available(self):
        for rec in self:
            rec.is_alternative_available = bool(rec.profile_id.alternative_vendor_ids.filtered("active"))

    @api.constrains("equipment_id", "company_id")
    def _check_company(self):
        for rec in self:
            if rec.equipment_id.company_id and rec.equipment_id.company_id != rec.company_id:
                raise ValidationError(_("Equipment company must match the spare risk profile company."))

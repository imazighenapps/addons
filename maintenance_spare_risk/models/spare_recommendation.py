# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SpareRecommendation(models.Model):
    _name = "spare.recommendation"
    _description = "Spare Part Recommendation"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "state asc, risk_level desc, create_date desc"

    name = fields.Char(default="New", copy=False, readonly=True)
    profile_id = fields.Many2one(
        "spare.risk.profile", required=True, ondelete="cascade", index=True, tracking=True)
    company_id = fields.Many2one(related="profile_id.company_id", store=True, readonly=True, index=True)
    product_id = fields.Many2one(related="profile_id.product_id", store=True, readonly=True)
    snapshot_id = fields.Many2one("spare.risk.snapshot", ondelete="set null", tracking=True)
    recommendation_type = fields.Selection([
        ("replenish", "Replenish"),
        ("transfer", "Transfer / Source"),
        ("repair", "Repair / Refurbish"),
        ("alternative", "Use Alternative Supplier"),
        ("review", "Review"),
    ], required=True, default="review", tracking=True)
    risk_level = fields.Selection([
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
        ("critical", "Critical"),
    ], required=True, default="medium", tracking=True)
    quantity = fields.Float(string="Suggested Quantity", default=0.0)
    suggested_vendor_id = fields.Many2one(
        "res.partner", string="Suggested Supplier", domain="[('supplier_rank', '>', 0)]")
    responsible_id = fields.Many2one(
        "res.users", string="Responsible", default=lambda self: self.env.user, tracking=True)
    due_date = fields.Date(tracking=True)
    state = fields.Selection([
        ("draft", "Draft"),
        ("ack", "Acknowledged"),
        ("done", "Done"),
        ("cancelled", "Cancelled"),
    ], default="draft", required=True, tracking=True, index=True)
    note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("spare.recommendation") or "New"
        return super().create(vals_list)

    def action_ack(self):
        self.write({"state": "ack"})

    def action_done(self):
        self.write({"state": "done"})
        self.mapped("snapshot_id").write({"state": "actioned"})

    def action_cancel(self):
        self.write({"state": "cancelled"})

    def action_reset_draft(self):
        self.write({"state": "draft"})

    def action_open_product(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "product.product",
            "res_id": self.product_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_replenishment_hint(self):
        self.ensure_one()
        # No automatic PO: open product form for user-driven replenishment.
        return self.action_open_product()

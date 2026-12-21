# -*- coding: utf-8 -*-
from odoo import fields, models


class SupplierDeliveryIssue(models.Model):
    _name = "supplier.delivery.issue"
    _description = "Supplier Delivery Issue"
    _inherit = ["mail.thread"]
    _order = "create_date desc"

    name = fields.Char(required=True, default="New")
    asn_id = fields.Many2one("supplier.asn", required=True, ondelete="cascade", index=True)
    asn_line_id = fields.Many2one("supplier.asn.line", ondelete="set null")
    company_id = fields.Many2one(related="asn_id.company_id", store=True, readonly=True)
    partner_id = fields.Many2one(related="asn_id.partner_id", store=True, readonly=True)
    issue_type = fields.Selection([
        ("late", "Late Delivery"),
        ("early", "Early Delivery"),
        ("shortage", "Shortage"),
        ("overage", "Overage"),
        ("reference", "Reference Mismatch"),
        ("other", "Other"),
    ], required=True, default="other", tracking=True)
    severity = fields.Selection([("low", "Low"), ("medium", "Medium"), ("high", "High")], default="medium", tracking=True)
    owner_id = fields.Many2one("res.users", default=lambda self: self.env.user, tracking=True)
    deadline = fields.Date(tracking=True)
    state = fields.Selection([("open", "Open"), ("in_progress", "In Progress"), ("done", "Resolved"), ("cancelled", "Cancelled")], default="open", tracking=True)
    resolution = fields.Text()

    def action_in_progress(self):
        self.write({"state": "in_progress"})

    def action_done(self):
        self.write({"state": "done"})

    def action_cancel(self):
        self.write({"state": "cancelled"})

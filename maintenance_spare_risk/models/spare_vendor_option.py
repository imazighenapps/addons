# -*- coding: utf-8 -*-
from odoo import fields, models


class SpareVendorOption(models.Model):
    _name = "spare.vendor.option"
    _description = "Spare Part Vendor Alternative"
    _order = "active desc, lead_time_days, price"

    profile_id = fields.Many2one(
        "spare.risk.profile", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="profile_id.company_id", store=True, readonly=True)
    vendor_id = fields.Many2one(
        "res.partner", string="Supplier", required=True,
        domain="[('supplier_rank', '>', 0)]")
    lead_time_days = fields.Integer(string="Lead Time (Days)", default=0)
    price = fields.Monetary(string="Indicative Price")
    currency_id = fields.Many2one(
        "res.currency", default=lambda self: self.env.company.currency_id)
    active = fields.Boolean(default=True)
    note = fields.Char()

    _lead_time_positive = models.Constraint(
        "CHECK(lead_time_days >= 0)",
        "Lead time cannot be negative.",
    )
    _price_positive = models.Constraint(
        "CHECK(price >= 0)",
        "Price cannot be negative.",
    )

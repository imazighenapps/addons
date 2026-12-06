# -*- coding: utf-8 -*-
from odoo import fields, models


class EcoImpact(models.Model):
    _name = "eco.impact"
    _description = "Engineering Change Impact"
    _order = "eco_id, id"

    eco_id = fields.Many2one("eco.request", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="eco_id.company_id", store=True, readonly=True)
    discipline = fields.Selection([
        ("engineering", "Engineering"),
        ("manufacturing", "Manufacturing"),
        ("quality", "Quality"),
        ("procurement", "Procurement"),
        ("inventory", "Inventory"),
        ("planning", "Planning"),
        ("other", "Other"),
    ], required=True, default="engineering")
    reviewer_id = fields.Many2one("res.users", string="Reviewer")
    risk_level = fields.Selection([
        ("low", "Low"), ("medium", "Medium"), ("high", "High"), ("critical", "Critical")
    ], default="medium", required=True)
    cost_impact = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="company_id.currency_id", store=True, readonly=True)
    lead_time_impact_days = fields.Float(string="Lead Time Impact (days)")
    conclusion = fields.Selection([
        ("pending", "Pending"), ("accept", "Accept"), ("mitigate", "Mitigate"), ("reject", "Reject")
    ], default="pending", required=True)
    notes = fields.Text()
    reviewed_at = fields.Datetime()

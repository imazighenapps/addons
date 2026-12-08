# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PoolAsset(models.Model):
    _name = "pool.pool"
    _description = "Built Pool"
    _order = "commissioning_date desc, id desc"
    _rec_name = "name"

    name = fields.Char(required=True)
    customer_id = fields.Many2one(
        "res.partner", string="Owner", required=True,
        domain="[('customer_rank', '>', 0)]")
    site_address = fields.Char(string="Site address")
    project_id = fields.Many2one(
        "pool.project", string="Construction project", ondelete="set null")
    pool_type = fields.Selection(
        [("in_ground", "In-ground concrete"), ("fiberglass", "Fiberglass shell"),
         ("vinyl", "Vinyl liner"), ("above_ground", "Above-ground"),
         ("indoor", "Indoor pool")],
        default="in_ground", required=True)
    volume_m3 = fields.Float(string="Volume (m³)")
    heating_system = fields.Char(string="Heating system")
    treatment_system = fields.Char(
        string="Treatment system", help="Salt, chlorine, UV...")
    equipment_notes = fields.Text(string="Equipment notes")
    commissioning_date = fields.Date(string="Commissioning date")
    warranty_expiry = fields.Date(string="Warranty expiry")
    maintenance_plan = fields.Selection(
        [("none", "No plan"), ("monthly", "Monthly visits"),
         ("seasonal", "Seasonal visits")],
        default="none", string="Maintenance plan")
    next_service_due = fields.Date(string="Next service due")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    notes = fields.Text()
    active = fields.Boolean(default=True)

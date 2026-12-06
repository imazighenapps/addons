# -*- coding: utf-8 -*-
from odoo import fields, models

class DowntimeLossRule(models.Model):
    _name = 'downtime.loss.rule'
    _description = 'Downtime Loss Rule'
    _order = 'name'
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id', store=True, readonly=True)
    quantity_per_hour = fields.Float(string='Qty Lost / Hour', default=0.0)
    cost_per_hour = fields.Monetary(string='Cost / Hour', currency_field='currency_id', default=0.0)
    note = fields.Text()

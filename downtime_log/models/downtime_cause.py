# -*- coding: utf-8 -*-
from odoo import fields, models

class DowntimeCause(models.Model):
    _name = 'downtime.cause'
    _description = 'Downtime Cause'
    _order = 'category_id, name'
    name = fields.Char(required=True)
    category_id = fields.Many2one('downtime.category', required=True, ondelete='restrict', index=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, index=True)
    description = fields.Text()

# -*- coding: utf-8 -*-
from odoo import fields, models

class DowntimeCategory(models.Model):
    _name = 'downtime.category'
    _description = 'Downtime Category'
    _order = 'name'
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, index=True)
    description = fields.Text()

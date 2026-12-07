# -*- coding: utf-8 -*-
from odoo import fields, models


class QuoteLostReason(models.Model):
    _name = "quote.lost.reason"
    _description = "Quotation Lost Reason"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)

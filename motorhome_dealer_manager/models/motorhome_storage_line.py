# -*- coding: utf-8 -*-
"""Storage contract task line (winterization / recommissioning / other)."""
from odoo import fields, models


class MotorhomeStorageLine(models.Model):
    _name = 'motorhome.storage.line'
    _description = 'Motorhome Storage Task Line'
    _order = 'contract_id, sequence, id'

    contract_id = fields.Many2one(
        comodel_name='motorhome.storage.contract', string='Contract',
        required=True, ondelete='cascade', check_company=True)
    sequence = fields.Integer(string='Sequence', required=True, default=10)
    task_type = fields.Selection(
        selection=[
            ('winterization', 'Winterization'),
            ('recommissioning', 'Recommissioning'),
            ('other', 'Other'),
        ], string='Task Type', required=True, default='other')
    name = fields.Char(string='Name', required=True)
    is_done = fields.Boolean(string='Done', required=True, default=False)
    done_date = fields.Date(string='Done Date')

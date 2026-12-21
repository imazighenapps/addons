# -*- coding: utf-8 -*-
from odoo import fields, models


class ChorusProStatusLog(models.Model):
    _name = 'chorus.pro.status.log'
    _description = 'Chorus Pro Status Log'
    _order = 'create_date desc, id desc'

    submission_id = fields.Many2one(
        'chorus.pro.submission', required=True, ondelete='cascade', index=True)
    status = fields.Char(required=True)
    chorus_status_raw = fields.Char(string='Raw Chorus Status')
    message = fields.Text()
    company_id = fields.Many2one(
        related='submission_id.company_id', store=True, readonly=True)

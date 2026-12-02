# -*- coding: utf-8 -*-
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    chorus_public_entity = fields.Boolean(string='Chorus Pro Public Entity')
    chorus_service_code = fields.Char(string='Chorus Service Code', help='Default service/execution code for Chorus Pro submissions.')
    chorus_engagement_code = fields.Char(string='Chorus Engagement Code (EJ)', help='Default engagement/commitment code for Chorus Pro submissions.')
    chorus_recipient_code = fields.Char(string='Chorus Recipient Code', help='Recipient/service code expected by Chorus Pro for this public entity.')

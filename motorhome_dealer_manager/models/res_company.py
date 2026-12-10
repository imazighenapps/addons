# -*- coding: utf-8 -*-
"""Company-level Motorhome configuration (spec section 5.1)."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = 'res.company'

    motorhome_default_engine_interval_months = fields.Integer(
        string='Default Engine Interval (months)',
        required=True, default=12,
        help='Default engine service interval copied to new units when '
             'the unit carries no explicit interval.')
    motorhome_default_habitation_interval_months = fields.Integer(
        string='Default Habitation Interval (months)',
        required=True, default=12,
        help='Default habitation (cell) service interval copied to new '
             'units when the unit carries no explicit interval.')
    motorhome_campaign_lead_days = fields.Integer(
        string='Campaign Lead Time (days)',
        required=True, default=30,
        help='Units due within this many days (overdue included) raise '
             'an annual service follow-up activity.')
    motorhome_income_account_id = fields.Many2one(
        comodel_name='account.account', string='Motorhome Income Account',
        ondelete='restrict', check_company=True,
        help='Fallback income account for Motorhome invoices when neither '
             'the product nor its category defines one. Domain in the '
             'company view: account_type = income.')

    @api.constrains('motorhome_default_engine_interval_months',
                    'motorhome_default_habitation_interval_months',
                    'motorhome_campaign_lead_days')
    def _constrains_motorhome_settings(self):
        for company in self:
            if company.motorhome_default_engine_interval_months <= 0:
                raise ValidationError(_(
                    'The default engine interval must be greater than 0.'))
            if company.motorhome_default_habitation_interval_months <= 0:
                raise ValidationError(_(
                    'The default habitation interval must be greater '
                    'than 0.'))
            if company.motorhome_campaign_lead_days < 0:
                raise ValidationError(_(
                    'The campaign lead time cannot be negative.'))

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionBilanCarboneEmissionFactor(models.Model):
    _name = 'environnement_gestion_bilan_carbone_emission_factor'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Emission Factor'
    _order = 'scope,  category,  name'

    state = fields.Selection([('draft', 'Draft'), ('published', 'Published'), ('retired', 'Retired')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Emission Factor", required=True, tracking=True, help="For example 'Natural gas - ADEME Base Empreinte 2024'.")
    scope = fields.Selection([('scope_1', 'Scope 1 - Direct Emissions'), ('scope_2', 'Scope 2 - Purchased Energy'), ('scope_3', 'Scope 3 - Value Chain')], string="GHG Scope", required=True)
    category = fields.Selection([('stationary_combustion', 'Stationary Combustion'), ('mobile_combustion', 'Mobile Combustion'), ('fugitive_emissions', 'Fugitive Emissions'), ('process_emissions', 'Industrial Process Emissions'), ('purchased_electricity', 'Purchased Electricity'), ('purchased_heat_steam', 'Purchased Heat and Steam'), ('purchased_goods', 'Purchased Goods and Services'), ('capital_goods', 'Capital Goods'), ('upstream_transport', 'Upstream Transport'), ('downstream_transport', 'Downstream Transport'), ('business_travel', 'Business Travel'), ('employee_commuting', 'Employee Commuting'), ('waste_treatment', 'Waste Treatment'), ('use_of_sold_products', 'Use of Sold Products'), ('end_of_life', 'End-of-Life Treatment')], string="Emission Category", required=True)
    unit = fields.Selection([('l', 'Litre'), ('m3', 'Cubic Metre'), ('kwh', 'Kilowatt-hour'), ('t', 'Tonne'), ('kg', 'Kilogram'), ('km', 'Kilometre'), ('eur', 'Euro')], string="Factor Unit", required=True, help="Unit of the activity data the factor applies to.")
    factor_kgco2e = fields.Float(string="Factor (kgCO2e/unit)", required=True, digits=(16, 4))
    source = fields.Selection([('ademe', 'ADEME Base Empreinte'), ('ipcc', 'IPCC 2006 Guidelines'), ('ghg_protocol', 'GHG Protocol'), ('defra', 'DEFRA / DESNZ'), ('supplier', 'Supplier Specific'), ('internal', 'Internal Measurement')], string="Factor Source", required=True)
    edition_year = fields.Integer(string="Edition Year")
    valid_from = fields.Date(string="Valid From")
    valid_until = fields.Date(string="Valid Until")
    biogenic_share_pct = fields.Float(string="Biogenic Share (%)", digits=(16, 1))
    gwp_set = fields.Selection([('ar4', 'IPCC AR4'), ('ar5', 'IPCC AR5'), ('ar6', 'IPCC AR6')], string="GWP Assessment Report", help="Global warming potential set used to convert CH4 and N2O into CO2 equivalent.")
    reference = fields.Char(string="Reference Document", help="Code or page of the published source, used for auditability.")
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.constrains('factor_kgco2e')
    def _check_factor_kgco2e(self):
        for record in self:
            if record.factor_kgco2e <= 0:
                raise ValidationError('An emission factor must be strictly positive.')

    @api.constrains('edition_year')
    def _check_edition_year(self):
        for record in self:
            if record.edition_year and (record.edition_year < 1990 or record.edition_year > 2100):
                raise ValidationError('Edition year must be between 1990 and 2100.')

    @api.constrains('valid_until')
    def _check_valid_until(self):
        for record in self:
            if record.valid_until and record.valid_from and record.valid_until < record.valid_from:
                raise ValidationError('End of validity must be after the start of validity.')

    @api.constrains('biogenic_share_pct')
    def _check_biogenic_share_pct(self):
        for record in self:
            if record.biogenic_share_pct < 0 or record.biogenic_share_pct > 100:
                raise ValidationError('Biogenic share must be between 0 and 100 percent.')

    def action_confirm(self):
        self.write({'state': 'retired'})

    def action_done(self):
        self.write({'state': 'published'})

    def action_reset(self):
        self.write({'state': 'draft'})

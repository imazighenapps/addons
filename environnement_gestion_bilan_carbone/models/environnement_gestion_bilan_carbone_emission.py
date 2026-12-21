# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionBilanCarboneEmission(models.Model):
    _name = 'environnement_gestion_bilan_carbone_emission'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Emission Post'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('calculated', 'Factors Applied'), ('validated', 'Validated'), ('consolidated', 'Consolidated')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Emission Post", required=True, tracking=True, help="Label of the post, for example 'Natural gas boiler - Plant A'.")
    scope = fields.Selection([('scope_1', 'Scope 1 - Direct Emissions'), ('scope_2', 'Scope 2 - Purchased Energy'), ('scope_3', 'Scope 3 - Value Chain')], string="GHG Scope", required=True, tracking=True, help="Scope of the GHG Protocol classification.")
    category = fields.Selection([('stationary_combustion', 'Stationary Combustion'), ('mobile_combustion', 'Mobile Combustion'), ('fugitive_emissions', 'Fugitive Emissions'), ('process_emissions', 'Industrial Process Emissions'), ('purchased_electricity', 'Purchased Electricity'), ('purchased_heat_steam', 'Purchased Heat and Steam'), ('purchased_goods', 'Purchased Goods and Services'), ('capital_goods', 'Capital Goods'), ('upstream_transport', 'Upstream Transport'), ('downstream_transport', 'Downstream Transport'), ('business_travel', 'Business Travel'), ('employee_commuting', 'Employee Commuting'), ('waste_treatment', 'Waste Treatment'), ('use_of_sold_products', 'Use of Sold Products'), ('end_of_life', 'End-of-Life Treatment')], string="Emission Category", required=True)
    facility = fields.Char(string="Facility", required=True, help="Site, plant or building where the activity takes place.")
    fiscal_year = fields.Integer(string="Reporting Year", required=True, index=True)
    quantity = fields.Float(string="Activity Data", required=True, help="Activity data expressed in the unit of the selected emission factor.", digits=(16, 3))
    unit = fields.Selection([('l', 'Litre'), ('m3', 'Cubic Metre'), ('kwh', 'Kilowatt-hour'), ('t', 'Tonne'), ('kg', 'Kilogram'), ('km', 'Kilometre'), ('eur', 'Euro')], string="Activity Unit")
    emission_factor_id = fields.Many2one('environnement_gestion_bilan_carbone_emission_factor', string="Emission Factor", required=True, ondelete='restrict')
    factor_value = fields.Float(string="Factor (kgCO2e/unit)", compute='_compute_factor_value', store=True, digits=(16, 4))
    tco2e = fields.Float(string="Emissions (tCO2e)", help="Activity data multiplied by the factor, converted from kilograms to tonnes of CO2 equivalent.", compute='_compute_tco2e', store=True, digits=(16, 3))
    data_quality = fields.Selection([('measured', 'Metered'), ('invoiced', 'Invoiced'), ('estimated', 'Estimated'), ('extrapolated', 'Extrapolated')], string="Data Quality", default='estimated', help="How the activity data was obtained, used by the auditor to grade the inventory.")
    uncertainty_pct = fields.Float(string="Uncertainty (%)", digits=(16, 1))
    biogenic = fields.Boolean(string="Biogenic Origin", help="Biomass-based activity data, reported outside the scope totals.")
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('emission_factor_id')
    def _compute_factor_value(self):
        for record in self:
            record.factor_value = record.emission_factor_id.factor_kgco2e if record.emission_factor_id else 0.0

    @api.depends('quantity', 'factor_value')
    def _compute_tco2e(self):
        for record in self:
            record.tco2e = round(record.quantity * record.factor_value / 1000.0, 3)

    @api.constrains('fiscal_year')
    def _check_fiscal_year(self):
        for record in self:
            if record.fiscal_year < 2000 or record.fiscal_year > 2100:
                raise ValidationError('Reporting year must be between 2000 and 2100.')

    @api.constrains('quantity')
    def _check_quantity(self):
        for record in self:
            if record.quantity < 0:
                raise ValidationError('Activity data cannot be negative.')

    @api.constrains('uncertainty_pct')
    def _check_uncertainty_pct(self):
        for record in self:
            if record.uncertainty_pct < 0 or record.uncertainty_pct > 100:
                raise ValidationError('Uncertainty must be between 0 and 100 percent.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_bilan_carbone_emission') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'calculated'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

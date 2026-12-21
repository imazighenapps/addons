# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionBilanCarboneReductionAction(models.Model):
    _name = 'environnement_gestion_bilan_carbone_reduction_action'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Reduction Action'
    _order = 'due_date,  name'

    state = fields.Selection([('draft', 'Draft'), ('approved', 'Approved'), ('running', 'Running'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reduction Action", required=True, tracking=True, help="For example 'Replace gas boiler with heat pump - Plant A'.")
    emission_id = fields.Many2one('environnement_gestion_bilan_carbone_emission', string="Emission Post", required=True, ondelete='cascade')
    action_type = fields.Selection([('energy_efficiency', 'Energy Efficiency'), ('fuel_switching', 'Fuel Switching'), ('refrigerant_replacement', 'Refrigerant Replacement'), ('renewable_ppa', 'Renewable Power Purchase'), ('logistics_optimisation', 'Logistics Optimisation'), ('supplier_engagement', 'Supplier Engagement'), ('process_redesign', 'Process Redesign'), ('building_insulation', 'Building Insulation')], string="Lever", required=True)
    expected_reduction_tco2e = fields.Float(string="Expected Reduction (tCO2e)", required=True, digits=(16, 3))
    verified_reduction_tco2e = fields.Float(string="Verified Reduction (tCO2e)", help="Reduction confirmed after a full year of measurement.", digits=(16, 3))
    realisation_pct = fields.Float(string="Realisation (%)", compute='_compute_realisation_pct', store=True, digits=(16, 1))
    investment_amount = fields.Float(string="Investment", help="Capital expenditure in company currency.", digits=(16, 2))
    annual_saving_amount = fields.Float(string="Annual Saving", help="Yearly operating saving in company currency.", digits=(16, 2))
    payback_years = fields.Float(string="Payback (years)", compute='_compute_payback_years', store=True, digits=(16, 1))
    start_date = fields.Date(string="Start Date")
    due_date = fields.Date(string="Due Date")
    progress_pct = fields.Integer(string="Progress (%)")
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('verified_reduction_tco2e', 'expected_reduction_tco2e')
    def _compute_realisation_pct(self):
        for record in self:
            record.realisation_pct = round(100.0 * record.verified_reduction_tco2e / record.expected_reduction_tco2e, 1) if record.expected_reduction_tco2e else 0.0

    @api.depends('investment_amount', 'annual_saving_amount')
    def _compute_payback_years(self):
        for record in self:
            record.payback_years = round(record.investment_amount / record.annual_saving_amount, 1) if record.annual_saving_amount else 0.0

    @api.constrains('expected_reduction_tco2e')
    def _check_expected_reduction_tco2e(self):
        for record in self:
            if record.expected_reduction_tco2e <= 0:
                raise ValidationError('Expected reduction must be strictly positive.')

    @api.constrains('verified_reduction_tco2e')
    def _check_verified_reduction_tco2e(self):
        for record in self:
            if record.verified_reduction_tco2e < 0:
                raise ValidationError('Verified reduction cannot be negative.')

    @api.constrains('due_date')
    def _check_due_date(self):
        for record in self:
            if record.due_date and record.start_date and record.due_date < record.start_date:
                raise ValidationError('Due date must be after the start date.')

    @api.constrains('progress_pct')
    def _check_progress_pct(self):
        for record in self:
            if record.progress_pct < 0 or record.progress_pct > 100:
                raise ValidationError('Progress must be between 0 and 100 percent.')

    def action_confirm(self):
        self.write({'state': 'approved'})

    def action_start(self):
        self.write({'state': 'running'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

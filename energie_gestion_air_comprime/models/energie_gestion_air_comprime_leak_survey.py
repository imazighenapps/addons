# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionAirComprimeLeakSurvey(models.Model):
    _name = 'energie_gestion_air_comprime_leak_survey'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Leak Survey'
    _order = 'survey_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('in_progress', 'In Progress'), ('completed', 'Completed'), ('verified', 'Verified')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Survey Reference", required=True, tracking=True)
    plant_area = fields.Char(string="Survey Area", help="Perimeter covered by the survey, for example assembly hall and warehouse.")
    survey_date = fields.Date(string="Survey Date", required=True, default=fields.Date.context_today)
    auditor_id = fields.Many2one('res.partner', string="Audit Company", help="Internal team or external company that performed the survey.", ondelete='set null')
    method = fields.Selection([('ultrasonic', 'Ultrasonic'), ('soap_bubble', 'Soap Bubble'), ('pressure_decay', 'Pressure Decay Test'), ('thermal_camera', 'Thermal Camera')], string="Detection Method")
    network_flow_m3_min = fields.Float(string="Measured Network Flow (m³/min)", help="Average flow produced during the survey, used to value the leakage rate.", digits=(16, 1))
    leaks_found = fields.Integer(string="Leaks Found")
    leaks_repaired = fields.Integer(string="Leaks Repaired")
    leakage_rate_percent = fields.Float(string="Leakage Rate (%)", help="Leak flow as a share of total network flow. A well maintained network stays below 10 percent.", digits=(16, 1))
    annual_loss_kwh = fields.Float(string="Annual Energy Loss (kWh)", help="Leak flow projected over 4000 operating hours at 0.12 kWh per cubic metre.", compute='_compute_annual_loss_kwh', store=True, digits=(16, 1))
    co2_kg_year = fields.Float(string="Avoided CO2 per Year (kg)", help="Energy loss multiplied by 0.4 kg CO2 per kWh of grid electricity.", compute='_compute_co2_kg_year', store=True, digits=(16, 1))
    repair_cost = fields.Float(string="Repair Cost", help="Quoted cost to repair the leaks identified by the survey.", digits=(16, 2))
    energy_price_per_kwh = fields.Float(string="Electricity Price (per kWh)", default=0.15, digits=(16, 4))
    payback_months = fields.Float(string="Repair Payback (months)", compute='_compute_payback_months', store=True, digits=(16, 1))
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('network_flow_m3_min', 'leakage_rate_percent')
    def _compute_annual_loss_kwh(self):
        for record in self:
            record.annual_loss_kwh = round(record.network_flow_m3_min * 60.0 * record.leakage_rate_percent / 100.0 * 4000.0 * 0.12, 1) if record.network_flow_m3_min and record.leakage_rate_percent else 0.0

    @api.depends('network_flow_m3_min', 'leakage_rate_percent')
    def _compute_co2_kg_year(self):
        for record in self:
            record.co2_kg_year = round(record.network_flow_m3_min * 60.0 * record.leakage_rate_percent / 100.0 * 4000.0 * 0.12 * 0.4, 1) if record.network_flow_m3_min and record.leakage_rate_percent else 0.0

    @api.depends('repair_cost', 'network_flow_m3_min', 'leakage_rate_percent', 'energy_price_per_kwh')
    def _compute_payback_months(self):
        for record in self:
            record.payback_months = round(record.repair_cost / (record.network_flow_m3_min * 60.0 * record.leakage_rate_percent / 100.0 * 4000.0 * 0.12 * record.energy_price_per_kwh / 12.0), 1) if record.network_flow_m3_min and record.leakage_rate_percent and record.energy_price_per_kwh else 0.0

    @api.constrains('leaks_repaired')
    def _check_leaks_repaired(self):
        for record in self:
            if record.leaks_repaired > record.leaks_found:
                raise ValidationError('Repaired leaks cannot exceed the number of leaks found.')

    @api.constrains('leakage_rate_percent')
    def _check_leakage_rate_percent(self):
        for record in self:
            if record.leakage_rate_percent < 0 or record.leakage_rate_percent > 100:
                raise ValidationError('Leakage rate must be between 0 and 100 percent.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_air_comprime_leak_survey') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'completed'})

    def action_reset(self):
        self.write({'state': 'draft'})

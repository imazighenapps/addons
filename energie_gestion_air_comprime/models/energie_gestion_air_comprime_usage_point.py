# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionAirComprimeUsagePoint(models.Model):
    _name = 'energie_gestion_air_comprime_usage_point'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Air Usage Point'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('leaking', 'Leaking'), ('isolated', 'Isolated')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Usage Point", required=True, tracking=True, help="Machine or workstation connected to the compressed air network.")
    compressor_id = fields.Many2one('energie_gestion_air_comprime_compressor', string="Supplied By", help="Compressor or network section that feeds this point.", ondelete='set null')
    department = fields.Selection([('production', 'Production'), ('packaging', 'Packaging'), ('workshop', 'Workshop'), ('laboratory', 'Laboratory'), ('warehouse', 'Warehouse'), ('painting', 'Painting Booth'), ('maintenance', 'Maintenance')], string="Department")
    required_flow_m3_min = fields.Float(string="Required Flow (m³/min)", default=0.5, help="Air flow consumed when the equipment runs at nominal rate.", digits=(16, 2))
    required_pressure_bar = fields.Float(string="Required Pressure (bar)", default=6.0, digits=(16, 1))
    duty_hours_per_day = fields.Float(string="Duty Hours per Day", default=8.0, digits=(16, 1))
    shift_pattern = fields.Selection([('one_shift', 'Single Shift'), ('two_shift', 'Two Shifts'), ('three_shift', 'Three Shifts'), ('continuous', 'Continuous 24/7')], string="Shift Pattern")
    leak_detected = fields.Boolean(string="Leak Detected", default=False)
    leak_flow_m3_min = fields.Float(string="Leak Flow (m³/min)", help="Leak flow estimated with an ultrasonic detector at the point of use.", digits=(16, 2))
    energy_price_per_kwh = fields.Float(string="Electricity Price (per kWh)", default=0.15, help="Price applied to value the wasted energy in local currency.", digits=(16, 4))
    leak_energy_kwh_year = fields.Float(string="Leak Energy per Year (kWh)", help="Leak flow converted to annual energy at 0.12 kWh per cubic metre over 250 working days.", compute='_compute_leak_energy_kwh_year', store=True, digits=(16, 1))
    leak_cost_year = fields.Float(string="Leak Cost per Year", compute='_compute_leak_cost_year', store=True, digits=(16, 2))
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('leak_flow_m3_min', 'duty_hours_per_day')
    def _compute_leak_energy_kwh_year(self):
        for record in self:
            record.leak_energy_kwh_year = round(record.leak_flow_m3_min * 60.0 * record.duty_hours_per_day * 250.0 * 0.12, 1) if record.leak_flow_m3_min else 0.0

    @api.depends('leak_flow_m3_min', 'duty_hours_per_day', 'energy_price_per_kwh')
    def _compute_leak_cost_year(self):
        for record in self:
            record.leak_cost_year = round(record.leak_flow_m3_min * 60.0 * record.duty_hours_per_day * 250.0 * 0.12 * record.energy_price_per_kwh, 2) if record.leak_flow_m3_min else 0.0

    @api.constrains('required_pressure_bar')
    def _check_required_pressure_bar(self):
        for record in self:
            if record.required_pressure_bar > 10.0:
                raise ValidationError('A pressure above 10 bar is not realistic for a workshop compressed air network.')

    @api.constrains('leak_flow_m3_min')
    def _check_leak_flow_m3_min(self):
        for record in self:
            if record.leak_detected and record.leak_flow_m3_min <= 0:
                raise ValidationError('Leak flow must be greater than zero when a leak is detected.')

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'isolated'})

    def action_reset(self):
        self.write({'state': 'draft'})

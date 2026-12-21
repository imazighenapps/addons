# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionCvcCircuit(models.Model):
    _name = 'energie_gestion_cvc_circuit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'HVAC Circuit'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('balanced', 'Balanced'), ('unbalanced', 'Unbalanced'), ('maintenance', 'Under Maintenance')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Circuit", required=True, tracking=True, help="Circuit name as shown on the hydraulic schematics.")
    unit_id = fields.Many2one('energie_gestion_cvc_unit', string="HVAC Unit", required=True, ondelete='cascade')
    circuit_type = fields.Selection([('heating_primary', 'Heating Primary'), ('heating_secondary', 'Heating Secondary'), ('chilled_water', 'Chilled Water'), ('domestic_hot_water', 'Domestic Hot Water'), ('condenser_water', 'Condenser Water'), ('glycol_loop', 'Glycol Loop')], string="Circuit Type")
    flow_rate_m3_h = fields.Float(string="Flow Rate (m³/h)", digits=(16, 2))
    supply_temp_c = fields.Float(string="Supply Temperature (°C)", digits=(16, 1))
    return_temp_c = fields.Float(string="Return Temperature (°C)", digits=(16, 1))
    design_delta_t_c = fields.Float(string="Design Delta T (°C)", help="Temperature difference the circuit was designed for.", digits=(16, 1))
    measured_delta_t_c = fields.Float(string="Measured Delta T (°C)", compute='_compute_measured_delta_t_c', store=True, digits=(16, 1))
    thermal_power_kw = fields.Float(string="Thermal Power (kW)", help="Water thermal power from flow and delta T, using 1.163 Wh per litre and kelvin.", compute='_compute_thermal_power_kw', store=True, digits=(16, 1))
    pump_power_kw = fields.Float(string="Pump Power (kW)", digits=(16, 2))
    pressure_drop_kpa = fields.Float(string="Pressure Drop (kPa)", digits=(16, 1))
    insulated = fields.Boolean(string="Insulated", default=True)
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('supply_temp_c', 'return_temp_c')
    def _compute_measured_delta_t_c(self):
        for record in self:
            record.measured_delta_t_c = round(record.supply_temp_c - record.return_temp_c, 1)

    @api.depends('flow_rate_m3_h', 'supply_temp_c', 'return_temp_c')
    def _compute_thermal_power_kw(self):
        for record in self:
            record.thermal_power_kw = round(1.163 * record.flow_rate_m3_h * (record.supply_temp_c - record.return_temp_c), 1)

    @api.constrains('flow_rate_m3_h')
    def _check_flow_rate_m3_h(self):
        for record in self:
            if record.flow_rate_m3_h < 0:
                raise ValidationError('Flow rate cannot be negative.')

    @api.constrains('supply_temp_c')
    def _check_supply_temp_c(self):
        for record in self:
            if abs(record.supply_temp_c - record.return_temp_c) > 30:
                raise ValidationError('Supply and return differ by more than 30 °C: check sensors or balancing.')

    def action_confirm(self):
        self.write({'state': 'balanced'})

    def action_done(self):
        self.write({'state': 'maintenance'})

    def action_reset(self):
        self.write({'state': 'draft'})

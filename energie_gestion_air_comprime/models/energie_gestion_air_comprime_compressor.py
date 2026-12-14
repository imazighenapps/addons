# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionAirComprimeCompressor(models.Model):
    _name = 'energie_gestion_air_comprime_compressor'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Air Compressor'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('running', 'Running'), ('standby', 'Standby'), ('maintenance', 'Maintenance'), ('retired', 'Retired')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Compressor Tag", required=True, tracking=True, help="Unique tag painted on the machine, for example COMP-01.")
    compressor_type = fields.Selection([('screw', 'Screw'), ('reciprocating', 'Reciprocating Piston'), ('scroll', 'Scroll'), ('centrifugal', 'Centrifugal'), ('vane', 'Rotary Vane')], string="Technology", required=True)
    manufacturer = fields.Char(string="Manufacturer")
    serial_number = fields.Char(string="Serial Number", tracking=True, help="Manufacturer serial number used for warranty and spare parts.")
    plant_area = fields.Char(string="Plant Area", help="Room or building where the compressor is installed.")
    rated_power_kw = fields.Float(string="Rated Motor Power (kW)", required=True, help="Nameplate motor power, used to compute specific power.", digits=(16, 1))
    free_air_delivery_m3_min = fields.Float(string="Free Air Delivery (m³/min)", help="Air flow delivered at the rated discharge pressure.", digits=(16, 1))
    working_pressure_bar = fields.Float(string="Working Pressure (bar)", default=7.0, help="Normal discharge pressure of the network.", digits=(16, 1))
    max_pressure_bar = fields.Float(string="Maximum Pressure (bar)", default=8.5, help="Highest discharge pressure allowed by the manufacturer.", digits=(16, 1))
    load_hours = fields.Integer(string="Total Load Hours", help="Cumulated running hours since commissioning, read on the hour meter.")
    commissioning_date = fields.Date(string="Commissioning Date")
    specific_power_kw_per_m3_min = fields.Float(string="Specific Power (kW per m³/min)", help="Rated power divided by free air delivery, the standard efficiency indicator.", compute='_compute_specific_power_kw_per_m3_min', store=True, digits=(16, 3))
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('rated_power_kw', 'free_air_delivery_m3_min')
    def _compute_specific_power_kw_per_m3_min(self):
        for record in self:
            record.specific_power_kw_per_m3_min = round(record.rated_power_kw / record.free_air_delivery_m3_min, 3) if record.free_air_delivery_m3_min else 0.0

    @api.constrains('max_pressure_bar')
    def _check_max_pressure_bar(self):
        for record in self:
            if record.working_pressure_bar > record.max_pressure_bar:
                raise ValidationError('Working pressure cannot exceed the compressor maximum pressure.')

    def action_confirm(self):
        self.write({'state': 'running'})

    def action_done(self):
        self.write({'state': 'retired'})

    def action_reset(self):
        self.write({'state': 'draft'})

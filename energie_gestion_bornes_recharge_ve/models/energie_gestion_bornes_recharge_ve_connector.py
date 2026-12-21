# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionBornesRechargeVeConnector(models.Model):
    _name = 'energie_gestion_bornes_recharge_ve_connector'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Charging Connector'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('faulted', 'Faulted'), ('retired', 'Retired')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Connector", required=True, tracking=True, help="Physical outlet label on the station, for example A1 or CCS-2.")
    station_id = fields.Many2one('energie_gestion_bornes_recharge_ve_station', string="Station", required=True, ondelete='cascade')
    connector_type = fields.Selection([('type2', 'Type 2'), ('ccs2', 'CCS Combo 2'), ('ccs1', 'CCS Combo 1'), ('chademo', 'CHAdeMO'), ('schuko', 'Schuko Socket'), ('type1', 'Type 1')], string="Connector Type")
    rated_power_kw = fields.Float(string="Rated Power (kW)", default=22.0, digits=(16, 1))
    operational_status = fields.Selection([('available', 'Available'), ('charging', 'Charging'), ('reserved', 'Reserved'), ('unavailable', 'Unavailable'), ('faulted', 'Faulted')], string="Operational Status")
    last_status_change = fields.Datetime(string="Last Status Change")
    error_code = fields.Char(string="Error Code", help="OCPP error code reported by the station, for example GroundFailure.")
    total_sessions = fields.Integer(string="Total Sessions")
    total_energy_kwh = fields.Float(string="Total Energy Delivered (kWh)", digits=(16, 1))
    energy_per_session_kwh = fields.Float(string="Energy per Session (kWh)", compute='_compute_energy_per_session_kwh', store=True, digits=(16, 1))
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('total_energy_kwh', 'total_sessions')
    def _compute_energy_per_session_kwh(self):
        for record in self:
            record.energy_per_session_kwh = round(record.total_energy_kwh / record.total_sessions, 1) if record.total_sessions else 0.0

    @api.constrains('rated_power_kw')
    def _check_rated_power_kw(self):
        for record in self:
            if record.station_id and record.rated_power_kw > record.station_id.max_power_kw:
                raise ValidationError('Connector power cannot exceed the station maximum power.')

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'retired'})

    def action_reset(self):
        self.write({'state': 'draft'})

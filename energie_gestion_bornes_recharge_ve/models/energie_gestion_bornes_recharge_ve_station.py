# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionBornesRechargeVeStation(models.Model):
    _name = 'energie_gestion_bornes_recharge_ve_station'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Charging Station'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('commissioned', 'Commissioned'), ('maintenance', 'Under Maintenance'), ('out_of_service', 'Out of Service'), ('retired', 'Retired')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Station Name", required=True, tracking=True, help="Name displayed to drivers, for example North Car Park P2.")
    site_name = fields.Char(string="Site", help="Building, car park or motorway area hosting the station.")
    location_type = fields.Selection([('parking_garage', 'Parking Garage'), ('depot', 'Depot'), ('public_road', 'Public Road'), ('retail', 'Retail Site'), ('workplace', 'Workplace'), ('motorway_service', 'Motorway Service Area')], string="Location Type")
    connector_count = fields.Integer(string="Connector Count", required=True, default=2)
    max_power_kw = fields.Float(string="Maximum Station Power (kW)", required=True, default=22.0, help="Power available when all connectors share the load.", digits=(16, 1))
    supply_type = fields.Selection([('ac_single_phase', 'AC Single Phase'), ('ac_three_phase', 'AC Three Phase'), ('dc_fast', 'DC Fast Charge'), ('dc_ultra_fast', 'DC Ultra Fast Charge')], string="Power Supply")
    ocpp_version = fields.Selection([('none', 'Not Connected'), ('ocpp_16j', 'OCPP 1.6J'), ('ocpp_201', 'OCPP 2.0.1'), ('ocpp_21', 'OCPP 2.1')], string="OCPP Version", help="Protocol version used by the back office to collect sessions.")
    default_price_per_kwh = fields.Float(string="Default Price (per kWh)", default=0.35, help="Price proposed when a charging session is recorded on this station.", digits=(16, 3))
    commissioning_date = fields.Date(string="Commissioning Date")
    last_inspection_date = fields.Date(string="Last Safety Inspection", help="Last electrical safety inspection of the station.")
    power_per_connector_kw = fields.Float(string="Power per Connector (kW)", compute='_compute_power_per_connector_kw', store=True, digits=(16, 1))
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('max_power_kw', 'connector_count')
    def _compute_power_per_connector_kw(self):
        for record in self:
            record.power_per_connector_kw = round(record.max_power_kw / record.connector_count, 1) if record.connector_count else 0.0

    @api.constrains('connector_count')
    def _check_connector_count(self):
        for record in self:
            if record.connector_count < 1:
                raise ValidationError('A charging station must have at least one connector.')

    @api.constrains('max_power_kw')
    def _check_max_power_kw(self):
        for record in self:
            if record.max_power_kw <= 0:
                raise ValidationError('Station power must be greater than zero.')

    def action_confirm(self):
        self.write({'state': 'commissioned'})

    def action_done(self):
        self.write({'state': 'retired'})

    def action_reset(self):
        self.write({'state': 'draft'})

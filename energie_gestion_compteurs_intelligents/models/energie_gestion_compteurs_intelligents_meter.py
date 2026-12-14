# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionCompteursIntelligentsMeter(models.Model):
    _name = 'energie_gestion_compteurs_intelligents_meter'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Smart Meter'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('commissioned', 'Commissioned'), ('suspended', 'Suspended'), ('faulty', 'Faulty'), ('decommissioned', 'Decommissioned')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Meter Serial", required=True, tracking=True, help="Serial number printed on the meter and used by the utility.")
    meter_type = fields.Selection([('electricity', 'Electricity'), ('gas', 'Natural Gas'), ('water', 'Water'), ('heat', 'Heat'), ('compressed_air', 'Compressed Air'), ('steam', 'Steam')], string="Meter Type")
    communication = fields.Selection([('lora', 'LoRaWAN'), ('nb_iot', 'NB-IoT'), ('gprs', 'GPRS'), ('plc', 'Power Line Carrier'), ('zigbee', 'Zigbee'), ('rs485', 'RS485 Bus'), ('ethernet', 'Ethernet')], string="Communication")
    protocol = fields.Selection([('mbus', 'M-Bus'), ('modbus_tcp', 'Modbus TCP'), ('dsmr', 'DSMR'), ('mqtt', 'MQTT'), ('iec_61850', 'IEC 61850'), ('proprietary', 'Proprietary')], string="Protocol")
    site = fields.Char(string="Site", help="Building, plant or delivery point where the meter is installed.")
    energy_unit = fields.Selection([('kwh', 'kWh'), ('m3', 'm³'), ('gj', 'GJ'), ('nm3', 'Nm³'), ('litres', 'Litres')], string="Reading Unit")
    register_count = fields.Integer(string="Tariff Registers", default=1, help="Number of tariff registers, for example peak and off-peak.")
    reading_frequency_minutes = fields.Integer(string="Reading Frequency (minutes)", default=60)
    signal_strength_dbm = fields.Integer(string="Signal Strength (dBm)", default=-70, help="Last radio signal level reported by the meter. Below -110 dBm readings become unreliable.")
    ct_ratio = fields.Float(string="Current Transformer Ratio", default=1.0, help="Multiplier applied to the raw current when a transformer is installed.", digits=(16, 1))
    installation_date = fields.Date(string="Installation Date")
    last_reading_date = fields.Date(string="Last Reading Date")
    readings_per_day = fields.Float(string="Readings per Day", help="Expected number of index readings transmitted every day.", compute='_compute_readings_per_day', store=True)
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('reading_frequency_minutes')
    def _compute_readings_per_day(self):
        for record in self:
            record.readings_per_day = round(1440.0 / record.reading_frequency_minutes, 0) if record.reading_frequency_minutes else 0.0

    @api.constrains('reading_frequency_minutes')
    def _check_reading_frequency_minutes(self):
        for record in self:
            if record.reading_frequency_minutes < 1:
                raise ValidationError('Reading frequency must be at least one minute.')

    @api.constrains('signal_strength_dbm')
    def _check_signal_strength_dbm(self):
        for record in self:
            if record.signal_strength_dbm > 0 or record.signal_strength_dbm < -130:
                raise ValidationError('Signal strength must be between -130 and 0 dBm.')

    def action_confirm(self):
        self.write({'state': 'commissioned'})

    def action_done(self):
        self.write({'state': 'decommissioned'})

    def action_reset(self):
        self.write({'state': 'draft'})

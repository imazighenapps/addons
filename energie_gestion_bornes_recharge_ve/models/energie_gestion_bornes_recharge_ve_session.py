# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionBornesRechargeVeSession(models.Model):
    _name = 'energie_gestion_bornes_recharge_ve_session'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Charging Session'
    _order = 'start_time desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('charging', 'Charging'), ('completed', 'Completed'), ('failed', 'Failed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Session Reference", required=True, tracking=True)
    connector_id = fields.Many2one('energie_gestion_bornes_recharge_ve_connector', string="Connector", required=True, ondelete='restrict')
    partner_id = fields.Many2one('res.partner', string="Driver Account", help="Subscriber or badge holder billed for the session.", ondelete='set null')
    vehicle_plate = fields.Char(string="Vehicle Plate")
    start_time = fields.Datetime(string="Start Time", required=True, default=fields.Datetime.now)
    end_time = fields.Datetime(string="End Time")
    energy_kwh = fields.Float(string="Energy Delivered (kWh)", required=True, digits=(16, 2))
    peak_power_kw = fields.Float(string="Peak Power (kW)", digits=(16, 1))
    price_per_kwh = fields.Float(string="Price (per kWh)", default=0.35, digits=(16, 3))
    amount_total = fields.Float(string="Session Amount", compute='_compute_amount_total', store=True, digits=(16, 2))
    duration_hours = fields.Float(string="Duration (hours)", compute='_compute_duration_hours', store=True, digits=(16, 2))
    average_power_kw = fields.Float(string="Average Power (kW)", help="Delivered energy divided by the session duration.", compute='_compute_average_power_kw', store=True, digits=(16, 2))
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('energy_kwh', 'price_per_kwh')
    def _compute_amount_total(self):
        for record in self:
            record.amount_total = round(record.energy_kwh * record.price_per_kwh, 2)

    @api.depends('start_time', 'end_time')
    def _compute_duration_hours(self):
        for record in self:
            record.duration_hours = round((record.end_time - record.start_time).total_seconds() / 3600.0, 2) if record.end_time and record.start_time else 0.0

    @api.depends('energy_kwh', 'start_time', 'end_time')
    def _compute_average_power_kw(self):
        for record in self:
            record.average_power_kw = round(record.energy_kwh / ((record.end_time - record.start_time).total_seconds() / 3600.0), 2) if record.end_time and record.start_time and record.end_time > record.start_time else 0.0

    @api.constrains('end_time')
    def _check_end_time(self):
        for record in self:
            if record.end_time and record.start_time and record.end_time < record.start_time:
                raise ValidationError('End time must be after the start time.')

    @api.constrains('energy_kwh')
    def _check_energy_kwh(self):
        for record in self:
            if record.energy_kwh < 0:
                raise ValidationError('Delivered energy cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_bornes_recharge_ve_session') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'charging'})

    def action_done(self):
        self.write({'state': 'completed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

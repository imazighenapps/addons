# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionConsommationDEauReading(models.Model):
    _name = 'environnement_gestion_consommation_d_eau_reading'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Water Reading'
    _order = 'reading_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    meter_id = fields.Many2one('environnement_gestion_consommation_d_eau_meter', string="Meter", required=True, index=True, ondelete='restrict')
    reading_date = fields.Date(string="Reading Date", required=True, default=fields.Date.context_today)
    index_m3 = fields.Float(string="Meter Index (m3)", required=True, digits=(16, 3))
    consumption_m3 = fields.Float(string="Consumption (m3)", required=True, digits=(16, 3))
    cost = fields.Float(string="Cost", digits=(16, 2))
    leak_detected = fields.Boolean(string="Leak Suspected")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('consumption_m3')
    def _check_consumption_m3(self):
        for record in self:
            if record.consumption_m3 is not None and record.consumption_m3 < 0:
                raise ValidationError('Consumption cannot be negative.')

    @api.constrains('cost')
    def _check_cost(self):
        for record in self:
            if (record.cost or 0.0) < 0:
                raise ValidationError('Cost cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_consommation_d_eau_reading') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'validated'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

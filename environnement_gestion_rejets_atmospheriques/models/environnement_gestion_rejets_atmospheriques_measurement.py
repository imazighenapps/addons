# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionRejetsAtmospheriquesMeasurement(models.Model):
    _name = 'environnement_gestion_rejets_atmospheriques_measurement'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Emission Measurement'
    _order = 'measurement_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated'), ('non_compliant', 'Non-Compliant')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    stack_id = fields.Many2one('environnement_gestion_rejets_atmospheriques_stack', string="Stack", required=True, index=True, ondelete='restrict')
    measurement_date = fields.Date(string="Measurement Date", required=True, default=fields.Date.context_today)
    pollutant = fields.Selection([('nox', 'NOx'), ('so2', 'SO2'), ('voc', 'VOC'), ('pm10', 'PM10'), ('pm25', 'PM2.5'), ('co', 'CO')], string="Pollutant", required=True)
    concentration_mg_nm3 = fields.Float(string="Concentration (mg/Nm3)", required=True, digits=(16, 3))
    limit_mg_nm3 = fields.Float(string="Regulatory Limit (mg/Nm3)", required=True, digits=(16, 3))
    exceedance = fields.Boolean(string="Exceedance", compute='_compute_exceedance', store=True)
    method = fields.Selection([('continuous', 'Continuous Monitoring'), ('periodic', 'Periodic Sampling')], string="Method")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.depends('concentration_mg_nm3', 'limit_mg_nm3')
    def _compute_exceedance(self):
        for record in self:
            record.exceedance = (record.concentration_mg_nm3 or 0.0) > (record.limit_mg_nm3 or 0.0)

    @api.constrains('concentration_mg_nm3')
    def _check_concentration_mg_nm3(self):
        for record in self:
            if record.concentration_mg_nm3 is not None and record.concentration_mg_nm3 < 0:
                raise ValidationError('Concentration cannot be negative.')

    @api.constrains('limit_mg_nm3')
    def _check_limit_mg_nm3(self):
        for record in self:
            if record.limit_mg_nm3 is not None and record.limit_mg_nm3 <= 0:
                raise ValidationError('Regulatory limit must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_rejets_atmospheriques_measurement') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'non_compliant'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

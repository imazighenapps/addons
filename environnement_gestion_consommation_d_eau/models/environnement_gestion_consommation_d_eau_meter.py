# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionConsommationDEauMeter(models.Model):
    _name = 'environnement_gestion_consommation_d_eau_meter'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Water Meter'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('inactive', 'Inactive')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    meter_name = fields.Char(string="Meter Name", required=True)
    location = fields.Char(string="Location", required=True)
    meter_type = fields.Selection([('potable', 'Potable Water'), ('process', 'Process Water'), ('cooling', 'Cooling Water'), ('irrigation', 'Irrigation')], string="Meter Type", required=True)
    install_date = fields.Date(string="Installation Date")
    alert_threshold_m3 = fields.Float(string="Monthly Alert Threshold (m3)", digits=(16, 2))
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('alert_threshold_m3')
    def _check_alert_threshold_m3(self):
        for record in self:
            if (record.alert_threshold_m3 or 0.0) < 0:
                raise ValidationError('Alert threshold cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_consommation_d_eau_meter') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'inactive'})

    def action_reset(self):
        self.write({'state': 'draft'})

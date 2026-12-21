# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionMaintenancePredictivesAsset(models.Model):
    _name = 'maintenance_gestion_maintenance_predictives_asset'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Monitored Asset'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('monitoring', 'Monitoring'), ('alert', 'Alert'), ('stopped', 'Stopped')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    asset_name = fields.Char(string="Asset Name", required=True)
    location = fields.Char(string="Location")
    sensor_type = fields.Selection([('vibration', 'Vibration'), ('temperature', 'Temperature'), ('current', 'Current'), ('pressure', 'Pressure')], string="Sensor Type", required=True)
    warning_threshold = fields.Float(string="Warning Threshold", required=True, default=50.0, digits=(16, 3))
    critical_threshold = fields.Float(string="Critical Threshold", required=True, default=80.0, digits=(16, 3))
    unit = fields.Char(string="Unit", required=True)
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('critical_threshold')
    def _check_critical_threshold(self):
        for record in self:
            if record.warning_threshold is not None and record.critical_threshold is not None and record.critical_threshold <= record.warning_threshold:
                raise ValidationError('Critical threshold must be greater than warning threshold.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_maintenance_predictives_asset') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'monitoring'})

    def action_done(self):
        self.write({'state': 'stopped'})

    def action_reset(self):
        self.write({'state': 'draft'})

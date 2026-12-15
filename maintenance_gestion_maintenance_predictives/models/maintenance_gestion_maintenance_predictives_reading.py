# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionMaintenancePredictivesReading(models.Model):
    _name = 'maintenance_gestion_maintenance_predictives_reading'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Sensor Reading'
    _order = 'reading_datetime desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('normal', 'Normal'), ('warning', 'Warning'), ('critical', 'Critical')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    asset_id = fields.Many2one('maintenance_gestion_maintenance_predictives_asset', string="Asset", required=True, index=True, ondelete='restrict')
    reading_datetime = fields.Datetime(string="Reading Date/Time", required=True, default=fields.Datetime.now)
    value = fields.Float(string="Measured Value", required=True, digits=(16, 4))
    status = fields.Selection([('normal', 'Normal'), ('warning', 'Warning'), ('critical', 'Critical')], string="Status", compute='_compute_status', store=True)
    recommendation = fields.Text(string="Recommendation")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('value', 'asset_id')
    def _compute_status(self):
        for record in self:
            record.status = 'critical' if record.asset_id and record.value >= record.asset_id.critical_threshold else ('warning' if record.asset_id and record.value >= record.asset_id.warning_threshold else 'normal')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_maintenance_predictives_reading') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'normal'})

    def action_done(self):
        self.write({'state': 'critical'})

    def action_reset(self):
        self.write({'state': 'draft'})

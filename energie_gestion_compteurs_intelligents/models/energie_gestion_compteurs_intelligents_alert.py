# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionCompteursIntelligentsAlert(models.Model):
    _name = 'energie_gestion_compteurs_intelligents_alert'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Consumption Alert'
    _order = 'alert_date desc,  name'

    state = fields.Selection([('draft', 'New'), ('acknowledged', 'Acknowledged'), ('resolved', 'Resolved'), ('ignored', 'Ignored')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Alert Reference", required=True, tracking=True)
    meter_id = fields.Many2one('energie_gestion_compteurs_intelligents_meter', string="Meter", required=True, ondelete='restrict')
    alert_date = fields.Datetime(string="Alert Date", default=fields.Datetime.now)
    alert_type = fields.Selection([('overconsumption', 'Overconsumption'), ('underconsumption', 'Underconsumption'), ('zero_consumption', 'Zero Consumption'), ('index_regression', 'Index Regression'), ('communication_loss', 'Communication Loss'), ('tamper_suspected', 'Tamper Suspected'), ('night_flow', 'Night Flow')], string="Alert Type")
    severity = fields.Selection([('info', 'Info'), ('warning', 'Warning'), ('major', 'Major'), ('critical', 'Critical')], string="Severity")
    threshold_percent = fields.Float(string="Threshold (%)", default=20.0, help="Allowed deviation before the alert is raised. Twenty percent is a common starting point.", digits=(16, 1))
    observed_value = fields.Float(string="Observed Value", digits=(16, 3))
    expected_value = fields.Float(string="Expected Value", digits=(16, 3))
    deviation_percent = fields.Float(string="Deviation (%)", compute='_compute_deviation_percent', store=True, digits=(16, 1))
    resolution_note = fields.Text(string="Resolution Note", help="Cause identified and action taken to close the alert.")
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('observed_value', 'expected_value')
    def _compute_deviation_percent(self):
        for record in self:
            record.deviation_percent = round(100.0 * (record.observed_value - record.expected_value) / record.expected_value, 1) if record.expected_value else 0.0

    @api.constrains('threshold_percent')
    def _check_threshold_percent(self):
        for record in self:
            if record.threshold_percent < 0:
                raise ValidationError('The alert threshold cannot be negative.')

    @api.constrains('observed_value')
    def _check_observed_value(self):
        for record in self:
            if record.observed_value < 0:
                raise ValidationError('The observed value cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_compteurs_intelligents_alert') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'acknowledged'})

    def action_done(self):
        self.write({'state': 'resolved'})

    def action_reset(self):
        self.write({'state': 'draft'})

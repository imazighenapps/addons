# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionCompteursIntelligentsReading(models.Model):
    _name = 'energie_gestion_compteurs_intelligents_reading'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Meter Reading'
    _order = 'reading_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated'), ('disputed', 'Disputed'), ('rejected', 'Rejected')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reading Reference", required=True, tracking=True)
    meter_id = fields.Many2one('energie_gestion_compteurs_intelligents_meter', string="Meter", required=True, ondelete='restrict')
    reading_date = fields.Datetime(string="Reading Date", required=True, default=fields.Datetime.now)
    index_value = fields.Float(string="Cumulative Index", required=True, help="Totalizer value read on the meter, in the meter reading unit.", digits=(16, 3))
    previous_index = fields.Float(string="Previous Index", help="Totalizer value of the previous reading, used to compute consumption.", digits=(16, 3))
    consumption = fields.Float(string="Consumption", compute='_compute_consumption', store=True, digits=(16, 3))
    unit = fields.Selection([('kwh', 'kWh'), ('m3', 'm³'), ('gj', 'GJ'), ('nm3', 'Nm³'), ('litres', 'Litres')], string="Unit")
    quality = fields.Selection([('actual', 'Actual'), ('estimated', 'Estimated'), ('corrected', 'Corrected'), ('missing', 'Missing')], string="Reading Quality")
    source = fields.Selection([('ami_push', 'AMI Push'), ('manual', 'Manual Entry'), ('gsm', 'GSM Collection'), ('api', 'Utility API'), ('estimated', 'Estimated')], string="Source")
    expected_consumption = fields.Float(string="Expected Consumption", help="Baseline consumption for the same period last year.", digits=(16, 3))
    drift_percent = fields.Float(string="Drift (%)", help="Deviation of the measured consumption against the baseline.", compute='_compute_drift_percent', store=True, digits=(16, 1))
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('index_value', 'previous_index')
    def _compute_consumption(self):
        for record in self:
            record.consumption = round(record.index_value - record.previous_index, 3) if record.previous_index is not None else 0.0

    @api.depends('index_value', 'previous_index', 'expected_consumption')
    def _compute_drift_percent(self):
        for record in self:
            record.drift_percent = round(100.0 * (record.index_value - record.previous_index) / record.expected_consumption, 1) if record.expected_consumption and record.previous_index is not None else 0.0

    @api.constrains('index_value')
    def _check_index_value(self):
        for record in self:
            if record.previous_index is not None and record.index_value < record.previous_index:
                raise ValidationError('The cumulative index cannot decrease between two readings.')

    @api.constrains('expected_consumption')
    def _check_expected_consumption(self):
        for record in self:
            if record.expected_consumption < 0:
                raise ValidationError('Expected consumption cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_compteurs_intelligents_reading') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'disputed'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

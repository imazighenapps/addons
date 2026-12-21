# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionCapaVerification(models.Model):
    _name = 'qualite_gestion_capa_verification'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Effectiveness Verification'
    _order = 'verification_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Planned'), ('done', 'Verified'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Verification Reference", required=True, index=True, size=32)
    capa_id = fields.Many2one('qualite_gestion_capa_capa', string="CAPA", required=True, index=True, ondelete='cascade')
    verification_date = fields.Date(string="Verification Date", required=True, default=fields.Date.context_today)
    method = fields.Selection([('data_review', 'Data Review'), ('process_audit', 'Process Audit'), ('sampling_check', 'Sampling Check'), ('kpi_trend', 'KPI Trend Analysis'), ('customer_feedback', 'Customer Feedback')], string="Verification Method", required=True, default='data_review')
    sample_size = fields.Integer(string="Sample Size", default=30, help="Number of records, units or events reviewed during the verification.")
    recurrence_observed = fields.Boolean(string="Recurrence Detected")
    result = fields.Selection([('effective', 'Effective'), ('partially_effective', 'Partially Effective'), ('not_effective', 'Not Effective')], string="Result", required=True, tracking=True, default='effective')
    score_before = fields.Float(string="Defect Rate Before (%)", default=0.0, digits=(16, 2))
    score_after = fields.Float(string="Defect Rate After (%)", default=0.0, digits=(16, 2))
    improvement = fields.Float(string="Improvement (points)", compute='_compute_improvement', store=True, digits=(16, 2))
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Verified By", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('score_before', 'score_after')
    def _compute_improvement(self):
        for record in self:
            record.improvement = round(record.score_before - record.score_after, 2)

    @api.constrains('sample_size')
    def _check_sample_size(self):
        for record in self:
            if record.sample_size < 1:
                raise ValidationError('The verification sample size must be at least one.')

    @api.constrains('result')
    def _check_result(self):
        for record in self:
            if record.recurrence_observed and record.result == 'effective':
                raise ValidationError('A verification reporting recurrence cannot be classified as effective.')

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

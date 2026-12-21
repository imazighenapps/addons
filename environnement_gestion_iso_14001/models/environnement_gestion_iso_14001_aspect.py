# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionIso14001Aspect(models.Model):
    _name = 'environnement_gestion_iso_14001_aspect'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Environmental Aspect'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    activity = fields.Char(string="Activity / Process", required=True)
    aspect = fields.Char(string="Environmental Aspect", required=True)
    impact = fields.Char(string="Environmental Impact", required=True)
    situation = fields.Selection([('normal', 'Normal'), ('abnormal', 'Abnormal'), ('emergency', 'Emergency')], string="Situation", required=True)
    severity = fields.Integer(string="Severity (1-5)", required=True)
    likelihood = fields.Integer(string="Likelihood (1-5)", required=True)
    significance = fields.Integer(string="Significance Score", compute='_compute_significance', store=True)
    control_measures = fields.Text(string="Control Measures")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('severity', 'likelihood')
    def _compute_significance(self):
        for record in self:
            record.significance = (record.severity or 0) * (record.likelihood or 0)

    @api.constrains('severity')
    def _check_severity(self):
        for record in self:
            if record.severity is not None and not (1 <= record.severity <= 5):
                raise ValidationError('Severity must be between 1 and 5.')

    @api.constrains('likelihood')
    def _check_likelihood(self):
        for record in self:
            if record.likelihood is not None and not (1 <= record.likelihood <= 5):
                raise ValidationError('Likelihood must be between 1 and 5.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_iso_14001_aspect') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

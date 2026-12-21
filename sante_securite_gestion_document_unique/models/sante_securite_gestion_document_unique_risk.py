# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionDocumentUniqueRisk(models.Model):
    _name = 'sante_securite_gestion_document_unique_risk'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Risk Assessment'
    _order = 'risk_score desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('assessed', 'Assessed'), ('action_planned', 'Action Planned'), ('closed', 'Closed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    unit_id = fields.Many2one('sante_securite_gestion_document_unique_unit', string="Work Unit", required=True, index=True, ondelete='restrict')
    hazard = fields.Char(string="Hazard", required=True)
    risk_family = fields.Selection([('physical', 'Physical'), ('chemical', 'Chemical'), ('biological', 'Biological'), ('ergonomic', 'Ergonomic'), ('psychosocial', 'Psychosocial'), ('mechanical', 'Mechanical')], string="Risk Family", required=True)
    severity = fields.Integer(string="Severity (1-4)", required=True)
    frequency = fields.Integer(string="Frequency (1-4)", required=True)
    control_level = fields.Integer(string="Control Level (1-4)", required=True, default=1)
    risk_score = fields.Integer(string="Risk Score", compute='_compute_risk_score', store=True)
    existing_measures = fields.Text(string="Existing Measures")
    planned_measures = fields.Text(string="Planned Measures")
    review_date = fields.Date(string="Next Review Date")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('severity', 'frequency', 'control_level')
    def _compute_risk_score(self):
        for record in self:
            record.risk_score = (record.severity or 0) * (record.frequency or 0) * (record.control_level or 0)

    @api.constrains('severity')
    def _check_severity(self):
        for record in self:
            if record.severity is not None and not (1 <= record.severity <= 4):
                raise ValidationError('Severity must be between 1 and 4.')

    @api.constrains('frequency')
    def _check_frequency(self):
        for record in self:
            if record.frequency is not None and not (1 <= record.frequency <= 4):
                raise ValidationError('Frequency must be between 1 and 4.')

    @api.constrains('control_level')
    def _check_control_level(self):
        for record in self:
            if record.control_level is not None and not (1 <= record.control_level <= 4):
                raise ValidationError('Control level must be between 1 and 4.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_document_unique_risk') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'assessed'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_reset(self):
        self.write({'state': 'draft'})

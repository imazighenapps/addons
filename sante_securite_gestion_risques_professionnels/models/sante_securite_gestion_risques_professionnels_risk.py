# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionRisquesProfessionnelsRisk(models.Model):
    _name = 'sante_securite_gestion_risques_professionnels_risk'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Occupational Risk'
    _order = 'priority desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('identified', 'Identified'), ('controlled', 'Controlled'), ('closed', 'Closed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    area_id = fields.Many2one('sante_securite_gestion_risques_professionnels_area', string="Work Area", required=True, index=True, ondelete='restrict')
    hazard = fields.Char(string="Hazard", required=True)
    risk_type = fields.Selection([('physical', 'Physical'), ('chemical', 'Chemical'), ('biological', 'Biological'), ('ergonomic', 'Ergonomic'), ('psychosocial', 'Psychosocial')], string="Risk Type", required=True)
    probability = fields.Integer(string="Probability (1-5)", required=True)
    severity = fields.Integer(string="Severity (1-5)", required=True)
    priority = fields.Integer(string="Priority Score", compute='_compute_priority', store=True)
    preventive_measure = fields.Text(string="Preventive Measure")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    due_date = fields.Date(string="Due Date")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('probability', 'severity')
    def _compute_priority(self):
        for record in self:
            record.priority = (record.probability or 0) * (record.severity or 0)

    @api.constrains('probability')
    def _check_probability(self):
        for record in self:
            if record.probability is not None and not (1 <= record.probability <= 5):
                raise ValidationError('Probability must be between 1 and 5.')

    @api.constrains('severity')
    def _check_severity(self):
        for record in self:
            if record.severity is not None and not (1 <= record.severity <= 5):
                raise ValidationError('Severity must be between 1 and 5.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_risques_professionnels_risk') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'identified'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_reset(self):
        self.write({'state': 'draft'})

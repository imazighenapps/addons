# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionIso9001Audit(models.Model):
    _name = 'qualite_gestion_iso_9001_audit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'QMS Internal Audit'
    _order = 'audit_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Planned'), ('done', 'Performed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    audit_kind = fields.Selection([('internal_audit', 'Internal Audit'), ('management_review', 'Management Review'), ('certification_audit', 'Certification Audit'), ('surveillance_audit', 'Surveillance Audit')], string="Audit Kind", required=True, default='internal_audit')
    process_id = fields.Many2one('qualite_gestion_iso_9001_process', string="Process Audited", required=True, index=True, ondelete='restrict')
    audit_date = fields.Date(string="Audit Date", required=True, tracking=True, default=fields.Date.context_today)
    lead_auditor_id = fields.Many2one('res.users', string="Lead Auditor", required=True, ondelete='restrict')
    conformity_score = fields.Float(string="Conformity Score (/100)", default=0.0, digits=(16, 1))
    major_findings = fields.Integer(string="Major Non-Conformities", default=0)
    minor_findings = fields.Integer(string="Minor Non-Conformities", default=0)
    conclusion = fields.Selection([('conforming', 'Conforming'), ('minor_nonconformity', 'Minor Non-Conformity'), ('major_nonconformity', 'Major Non-Conformity'), ('not_applicable', 'Not Applicable')], string="Conclusion", required=True, default='conforming')
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Audit Coordinator", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('conformity_score')
    def _check_conformity_score(self):
        for record in self:
            if record.conformity_score < 0 or record.conformity_score > 100:
                raise ValidationError('The conformity score must be between 0 and 100.')

    @api.constrains('conclusion')
    def _check_conclusion(self):
        for record in self:
            if record.conclusion == 'conforming' and (record.major_findings > 0 or record.minor_findings > 0):
                raise ValidationError('An audit concluded as conforming cannot report non-conformities.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_iso_9001_audit') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

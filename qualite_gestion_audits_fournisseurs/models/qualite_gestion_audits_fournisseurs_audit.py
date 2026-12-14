# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionAuditsFournisseursAudit(models.Model):
    _name = 'qualite_gestion_audits_fournisseurs_audit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Supplier Audit'
    _order = 'audit_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Scheduled'), ('done', 'Completed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    supplier_id = fields.Many2one('qualite_gestion_audits_fournisseurs_supplier', string="Supplier", required=True, index=True, tracking=True, ondelete='cascade')
    audit_type = fields.Selection([('initial', 'Initial Approval'), ('periodic', 'Periodic'), ('for_cause', 'For Cause'), ('follow_up', 'Follow-Up'), ('recertification', 'Recertification')], string="Audit Type", required=True, default='periodic')
    audit_date = fields.Date(string="Audit Date", required=True, tracking=True, default=fields.Date.context_today)
    auditor_id = fields.Many2one('res.users', string="Lead Auditor", ondelete='set null')
    scope = fields.Text(string="Audit Scope", help="Processes, production lines and sites covered by the audit.")
    score_total = fields.Float(string="Total Score (/100)", tracking=True, help="Weighted result of the rating grid, out of 100.", digits=(16, 1))
    grade = fields.Selection([('a', 'Grade A (90-100)'), ('b', 'Grade B (75-89)'), ('c', 'Grade C (60-74)'), ('d', 'Grade D (below 60)')], string="Audit Grade", compute='_compute_grade', store=True)
    decision = fields.Selection([('approved', 'Approved'), ('conditional', 'Conditionally Approved'), ('rejected', 'Rejected')], string="Homologation Decision", tracking=True, default='conditional')
    finding_ids = fields.One2many('qualite_gestion_audits_fournisseurs_finding', 'audit_id', string="Findings")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Audit Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('score_total')
    def _compute_grade(self):
        for record in self:
            record.grade = 'a' if record.score_total >= 90 else 'b' if record.score_total >= 75 else 'c' if record.score_total >= 60 else 'd'

    @api.constrains('score_total')
    def _check_score_total(self):
        for record in self:
            if record.score_total < 0 or record.score_total > 100:
                raise ValidationError('The total score must be between 0 and 100.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_audits_fournisseurs_audit') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

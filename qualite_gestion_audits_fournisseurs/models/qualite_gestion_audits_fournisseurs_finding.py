# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionAuditsFournisseursFinding(models.Model):
    _name = 'qualite_gestion_audits_fournisseurs_finding'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Audit Finding'
    _order = 'due_date,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Open'), ('done', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    audit_id = fields.Many2one('qualite_gestion_audits_fournisseurs_audit', string="Audit", required=True, index=True, ondelete='cascade')
    description = fields.Char(string="Finding", required=True, tracking=True, size=128)
    finding_class = fields.Selection([('critical', 'Critical Non-Conformity'), ('major', 'Major Non-Conformity'), ('minor', 'Minor Non-Conformity'), ('observation', 'Observation'), ('opportunity', 'Improvement Opportunity')], string="Classification", required=True, default='minor')
    clause_reference = fields.Char(string="ISO 9001 Clause", help="Clause of the standard that is not met, for example 8.4.1.", size=16)
    action_plan = fields.Text(string="Corrective Action Plan")
    responsible_id = fields.Many2one('res.users', string="Action Owner", ondelete='set null')
    due_date = fields.Date(string="Due Date")
    closed_date = fields.Date(string="Closure Date", tracking=True)
    weight = fields.Integer(string="Score Weight", help="Penalty points deducted from the audit score.", compute='_compute_weight', store=True)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('finding_class')
    def _compute_weight(self):
        for record in self:
            record.weight = {'critical': 8, 'major': 5, 'minor': 2, 'observation': 1, 'opportunity': 0}.get(record.finding_class, 0)

    @api.constrains('closed_date')
    def _check_closed_date(self):
        for record in self:
            if record.closed_date and record.audit_id.audit_date and record.closed_date < record.audit_id.audit_date:
                raise ValidationError('A finding cannot be closed before the audit date.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_audits_fournisseurs_finding') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

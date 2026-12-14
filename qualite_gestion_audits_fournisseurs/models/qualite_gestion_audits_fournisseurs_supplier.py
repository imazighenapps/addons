# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionAuditsFournisseursSupplier(models.Model):
    _name = 'qualite_gestion_audits_fournisseurs_supplier'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Audited Supplier'
    _order = 'name'

    state = fields.Selection([('draft', 'New'), ('confirmed', 'Under Review'), ('done', 'Homologated'), ('cancelled', 'Suspended')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Supplier Name", required=True, index=True, tracking=True, size=128)
    partner_id = fields.Many2one('res.partner', string="Contact", ondelete='restrict')
    supplier_code = fields.Char(string="Vendor Code", index=True, size=16)
    audit_frequency_months = fields.Integer(string="Audit Cycle (Months)", required=True, default=12, help="Interval between two periodic audits, in months.")
    last_audit_date = fields.Date(string="Last Audit Date")
    next_audit_date = fields.Date(string="Next Audit Date", tracking=True)
    audit_ids = fields.One2many('qualite_gestion_audits_fournisseurs_audit', 'supplier_id', string="Audits")
    last_score = fields.Float(string="Last Audit Score (/100)", compute='_compute_last_score', store=True, digits=(16, 1))
    is_critical = fields.Boolean(string="Critical Supplier", help="Critical suppliers require a tightened audit cycle.")
    certification_expiry = fields.Date(string="ISO 9001 Certificate Expiry")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Buyer in Charge", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('audit_ids')
    def _compute_last_score(self):
        for record in self:
            record.last_score = round(sum(record.audit_ids.mapped('score_total')) / len(record.audit_ids), 1) if record.audit_ids else 0.0

    @api.constrains('audit_frequency_months')
    def _check_audit_frequency_months(self):
        for record in self:
            if record.audit_frequency_months < 1:
                raise ValidationError('The audit cycle must be at least one month.')

    @api.constrains('next_audit_date')
    def _check_next_audit_date(self):
        for record in self:
            if record.next_audit_date and record.last_audit_date and record.next_audit_date <= record.last_audit_date:
                raise ValidationError('The next audit date must be after the last audit date.')

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

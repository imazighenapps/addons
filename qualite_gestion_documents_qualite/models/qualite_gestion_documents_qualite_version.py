# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionDocumentsQualiteVersion(models.Model):
    _name = 'qualite_gestion_documents_qualite_version'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Document Version'
    _order = 'document_id,  revision_date desc'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Under Approval'), ('done', 'Approved'), ('cancelled', 'Withdrawn')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    document_id = fields.Many2one('qualite_gestion_documents_qualite_document', string="Document", required=True, index=True, ondelete='cascade')
    version_label = fields.Char(string="Version", required=True, tracking=True, help="Revision letter or number, for example B or 2.0.", size=16)
    revision_date = fields.Date(string="Revision Date", required=True, default=fields.Date.context_today)
    author_id = fields.Many2one('res.users', string="Author", required=True, ondelete='restrict')
    approver_id = fields.Many2one('res.users', string="Approver", ondelete='set null')
    approval_date = fields.Date(string="Approval Date", tracking=True)
    change_summary = fields.Text(string="Change Summary")
    is_current = fields.Boolean(string="Current Version")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('approval_date')
    def _check_approval_date(self):
        for record in self:
            if record.approval_date and record.revision_date and record.approval_date < record.revision_date:
                raise ValidationError('The approval date cannot precede the revision date.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_documents_qualite_version') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionDocumentsQualiteDocument(models.Model):
    _name = 'qualite_gestion_documents_qualite_document'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Quality Document'
    _order = 'document_type,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'In Approval'), ('done', 'Approved'), ('cancelled', 'Obsolete')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    document_type = fields.Selection([('quality_manual', 'Quality Manual'), ('procedure', 'Procedure'), ('work_instruction', 'Work Instruction'), ('form', 'Form'), ('policy', 'Policy'), ('specification', 'Specification'), ('external_standard', 'External Standard'), ('record', 'Record')], string="Document Type", required=True, default='procedure')
    process_area = fields.Selection([('management', 'Management'), ('sales', 'Sales'), ('design', 'Design'), ('purchasing', 'Purchasing'), ('production', 'Production'), ('quality', 'Quality'), ('maintenance', 'Maintenance'), ('logistics', 'Logistics'), ('human_resources', 'Human Resources')], string="Process Area", required=True, default='quality')
    doc_reference = fields.Char(string="Document Code", required=True, index=True, tracking=True, help="Controlled reference used on the floor, for example PR-QA-012.", size=32)
    owner_id = fields.Many2one('res.users', string="Document Owner", required=True, ondelete='restrict')
    review_interval_months = fields.Integer(string="Review Cycle (Months)", required=True, default=12)
    last_review_date = fields.Date(string="Last Review Date")
    next_review_date = fields.Date(string="Next Review Date", tracking=True)
    version_ids = fields.One2many('qualite_gestion_documents_qualite_version', 'document_id', string="Versions")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('review_interval_months')
    def _check_review_interval_months(self):
        for record in self:
            if record.review_interval_months < 1:
                raise ValidationError('The review cycle must be at least one month.')

    @api.constrains('next_review_date')
    def _check_next_review_date(self):
        for record in self:
            if record.next_review_date and record.last_review_date and record.next_review_date <= record.last_review_date:
                raise ValidationError('The next review date must be after the last review date.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_documents_qualite_document') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

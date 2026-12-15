# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionDocumentsQualiteDistribution(models.Model):
    _name = 'qualite_gestion_documents_qualite_distribution'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Document Distribution'
    _order = 'distributed_on desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Issued'), ('done', 'Acknowledged'), ('cancelled', 'Withdrawn')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    version_id = fields.Many2one('qualite_gestion_documents_qualite_version', string="Document Version", required=True, index=True, ondelete='cascade')
    recipient_type = fields.Selection([('employee', 'Employee'), ('department', 'Department'), ('supplier', 'Supplier'), ('customer', 'Customer'), ('certification_body', 'Certification Body')], string="Recipient Type", required=True, default='employee')
    recipient_id = fields.Many2one('res.partner', string="Recipient", ondelete='restrict')
    copies = fields.Integer(string="Number of Copies", default=1)
    distributed_on = fields.Date(string="Distribution Date", default=fields.Date.context_today)
    acknowledgment_required = fields.Boolean(string="Acknowledgement Required", default=True)
    acknowledgment_date = fields.Date(string="Acknowledgement Date", tracking=True)
    is_pending_ack = fields.Boolean(string="Pending Acknowledgement", compute='_compute_is_pending_ack', store=True)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Issued By", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('acknowledgment_required', 'acknowledgment_date')
    def _compute_is_pending_ack(self):
        for record in self:
            record.is_pending_ack = bool(record.acknowledgment_required and not record.acknowledgment_date)

    @api.constrains('copies')
    def _check_copies(self):
        for record in self:
            if record.copies < 1:
                raise ValidationError('At least one controlled copy must be issued.')

    @api.constrains('acknowledgment_date')
    def _check_acknowledgment_date(self):
        for record in self:
            if record.acknowledgment_date and record.distributed_on and record.acknowledgment_date < record.distributed_on:
                raise ValidationError('The acknowledgement date cannot precede the distribution date.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_documents_qualite_distribution') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionDocumentUniqueUnit(models.Model):
    _name = 'sante_securite_gestion_document_unique_unit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Work Unit'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    unit_name = fields.Char(string="Work Unit Name", required=True)
    location = fields.Char(string="Location")
    manager_id = fields.Many2one('res.users', string="Manager", ondelete='set null')
    employee_count = fields.Integer(string="Employee Count", default=1)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('employee_count')
    def _check_employee_count(self):
        for record in self:
            if (record.employee_count or 0) < 0:
                raise ValidationError('Employee count cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_document_unique_unit') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

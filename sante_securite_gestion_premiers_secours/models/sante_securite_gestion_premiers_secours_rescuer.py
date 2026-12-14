# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionPremiersSecoursRescuer(models.Model):
    _name = 'sante_securite_gestion_premiers_secours_rescuer'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'First Aider'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    employee_name = fields.Char(string="Employee Name", required=True)
    location = fields.Char(string="Work Location", required=True)
    certification_date = fields.Date(string="Certification Date", required=True)
    expiry_date = fields.Date(string="Expiry Date", required=True)
    is_valid = fields.Boolean(string="Certification Valid", compute='_compute_is_valid', store=True)
    phone = fields.Char(string="Phone")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('expiry_date')
    def _compute_is_valid(self):
        for record in self:
            record.is_valid = bool(record.expiry_date and record.expiry_date >= __import__('datetime').date.today())

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_premiers_secours_rescuer') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

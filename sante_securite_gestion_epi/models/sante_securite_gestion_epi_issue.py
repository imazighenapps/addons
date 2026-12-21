# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionEpiIssue(models.Model):
    _name = 'sante_securite_gestion_epi_issue'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'PPE Issuance'
    _order = 'issue_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('issued', 'Issued'), ('returned', 'Returned'), ('expired', 'Expired')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    ppe_id = fields.Many2one('sante_securite_gestion_epi_item', string="PPE Item", required=True, index=True, ondelete='restrict')
    employee_name = fields.Char(string="Employee", required=True)
    issue_date = fields.Date(string="Issue Date", required=True, default=fields.Date.context_today)
    expiry_date = fields.Date(string="Expiry Date")
    quantity = fields.Integer(string="Quantity", required=True, default=1)
    size = fields.Char(string="Size")
    is_expired = fields.Boolean(string="Expired", compute='_compute_is_expired', store=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('expiry_date')
    def _compute_is_expired(self):
        for record in self:
            record.is_expired = bool(record.expiry_date and record.expiry_date < __import__('datetime').date.today())

    @api.constrains('quantity')
    def _check_quantity(self):
        for record in self:
            if record.quantity is not None and record.quantity <= 0:
                raise ValidationError('Quantity must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_epi_issue') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'issued'})

    def action_done(self):
        self.write({'state': 'returned'})

    def action_reset(self):
        self.write({'state': 'draft'})

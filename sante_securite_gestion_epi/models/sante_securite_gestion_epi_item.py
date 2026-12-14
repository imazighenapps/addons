# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionEpiItem(models.Model):
    _name = 'sante_securite_gestion_epi_item'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'PPE Item'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    ppe_name = fields.Char(string="PPE Name", required=True)
    category = fields.Selection([('head', 'Head Protection'), ('eye', 'Eye Protection'), ('hearing', 'Hearing Protection'), ('respiratory', 'Respiratory Protection'), ('hand', 'Hand Protection'), ('foot', 'Foot Protection'), ('fall', 'Fall Protection'), ('body', 'Body Protection')], string="Category", required=True)
    standard = fields.Char(string="Standard (EN/ISO)")
    stock_qty = fields.Integer(string="Stock Quantity", default=0)
    min_qty = fields.Integer(string="Minimum Quantity", default=0)
    reorder_needed = fields.Boolean(string="Reorder Needed", compute='_compute_reorder_needed', store=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('stock_qty', 'min_qty')
    def _compute_reorder_needed(self):
        for record in self:
            record.reorder_needed = (record.stock_qty or 0) <= (record.min_qty or 0)

    @api.constrains('stock_qty')
    def _check_stock_qty(self):
        for record in self:
            if (record.stock_qty or 0) < 0:
                raise ValidationError('Stock quantity cannot be negative.')

    @api.constrains('min_qty')
    def _check_min_qty(self):
        for record in self:
            if (record.min_qty or 0) < 0:
                raise ValidationError('Minimum quantity cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_epi_item') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

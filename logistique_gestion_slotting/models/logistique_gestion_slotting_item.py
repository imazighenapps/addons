# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionSlottingItem(models.Model):
    _name = 'logistique_gestion_slotting_item'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Slotted Item'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    product_name = fields.Char(string="Product Name", required=True)
    sku_code = fields.Char(string="SKU Code", required=True, index=True)
    rotation_class = fields.Selection([('A', 'A - Fast'), ('B', 'B - Medium'), ('C', 'C - Slow')], string="Rotation Class", required=True)
    picks_per_month = fields.Integer(string="Picks per Month", default=0)
    current_location = fields.Char(string="Current Location", required=True)
    recommended_location = fields.Char(string="Recommended Location")
    weight_kg = fields.Float(string="Weight (kg)", digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('picks_per_month')
    def _check_picks_per_month(self):
        for record in self:
            if (record.picks_per_month or 0) < 0:
                raise ValidationError('Picks per month cannot be negative.')

    @api.constrains('weight_kg')
    def _check_weight_kg(self):
        for record in self:
            if (record.weight_kg or 0.0) < 0:
                raise ValidationError('Weight cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_slotting_item') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

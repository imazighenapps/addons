# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionEconomieCirculaireFlow(models.Model):
    _name = 'environnement_gestion_economie_circulaire_flow'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Material Flow'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    flow_name = fields.Char(string="Flow Name", required=True)
    flow_type = fields.Selection([('input', 'Input'), ('output', 'Output'), ('byproduct', 'By-Product')], string="Flow Type", required=True)
    material = fields.Char(string="Material", required=True)
    quantity_t = fields.Float(string="Quantity (t)", required=True, digits=(16, 3))
    recycled_content_pct = fields.Float(string="Recycled Content (%)", digits=(16, 2))
    period = fields.Char(string="Period (YYYY-MM)", required=True)
    site = fields.Char(string="Site", required=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('quantity_t')
    def _check_quantity_t(self):
        for record in self:
            if record.quantity_t is not None and record.quantity_t < 0:
                raise ValidationError('Quantity cannot be negative.')

    @api.constrains('recycled_content_pct')
    def _check_recycled_content_pct(self):
        for record in self:
            if record.recycled_content_pct is not None and not (0.0 <= record.recycled_content_pct <= 100.0):
                raise ValidationError('Recycled content must be between 0 and 100 percent.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_economie_circulaire_flow') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

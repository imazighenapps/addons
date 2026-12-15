# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionEmpreinteCarboneLine(models.Model):
    _name = 'environnement_gestion_empreinte_carbone_line'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Footprint Line'
    _order = 'sequence,  name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Label", required=True)
    product_id = fields.Many2one('environnement_gestion_empreinte_carbone_product', string="Product Footprint", required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(string="Sequence", default=10)
    stage = fields.Selection([('materials', 'Raw Materials'), ('manufacturing', 'Manufacturing'), ('transport', 'Transport'), ('use', 'Use'), ('end_of_life', 'End of Life')], string="Lifecycle Stage", required=True)
    quantity = fields.Float(string="Quantity", required=True, digits=(16, 4))
    unit = fields.Char(string="Unit", required=True)
    emission_factor = fields.Float(string="Emission Factor (kgCO2e/unit)", required=True, digits=(16, 6))
    co2e_kg = fields.Float(string="CO2e (kg)", compute='_compute_co2e_kg', store=True, digits=(16, 4))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('quantity', 'emission_factor')
    def _compute_co2e_kg(self):
        for record in self:
            record.co2e_kg = round((record.quantity or 0.0) * (record.emission_factor or 0.0), 4)

    @api.constrains('quantity')
    def _check_quantity(self):
        for record in self:
            if record.quantity is not None and record.quantity < 0:
                raise ValidationError('Quantity cannot be negative.')

    @api.constrains('emission_factor')
    def _check_emission_factor(self):
        for record in self:
            if record.emission_factor is not None and record.emission_factor < 0:
                raise ValidationError('Emission factor cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_empreinte_carbone_line') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'active'})

    def action_reset(self):
        self.write({'state': 'draft'})

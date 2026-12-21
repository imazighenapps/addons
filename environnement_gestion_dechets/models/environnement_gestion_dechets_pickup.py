# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionDechetsPickup(models.Model):
    _name = 'environnement_gestion_dechets_pickup'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Waste Pickup'
    _order = 'pickup_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('scheduled', 'Scheduled'), ('collected', 'Collected'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    stream_id = fields.Many2one('environnement_gestion_dechets_stream', string="Waste Stream", required=True, index=True, ondelete='restrict')
    pickup_date = fields.Date(string="Pickup Date", required=True, default=fields.Date.context_today)
    carrier_name = fields.Char(string="Carrier")
    destination = fields.Char(string="Treatment Destination", required=True)
    quantity_kg = fields.Float(string="Quantity (kg)", required=True, digits=(16, 2))
    treatment_method = fields.Selection([('recycling', 'Recycling'), ('recovery', 'Energy Recovery'), ('landfill', 'Landfill'), ('incineration', 'Incineration'), ('reuse', 'Reuse')], string="Treatment Method", required=True)
    manifest_number = fields.Char(string="Waste Manifest Number")
    cost = fields.Float(string="Cost", digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('quantity_kg')
    def _check_quantity_kg(self):
        for record in self:
            if record.quantity_kg is not None and record.quantity_kg <= 0:
                raise ValidationError('Quantity must be greater than zero kg.')

    @api.constrains('cost')
    def _check_cost(self):
        for record in self:
            if (record.cost or 0.0) < 0:
                raise ValidationError('Cost cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_dechets_pickup') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'scheduled'})

    def action_done(self):
        self.write({'state': 'collected'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

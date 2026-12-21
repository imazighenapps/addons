# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionBonsDeLivraisonDelivery(models.Model):
    _name = 'logistique_gestion_bons_de_livraison_delivery'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Delivery Note'
    _order = 'delivery_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('dispatched', 'Dispatched'), ('delivered', 'Delivered'), ('disputed', 'Disputed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    partner_id = fields.Many2one('res.partner', string="Customer", required=True, ondelete='restrict')
    origin = fields.Char(string="Origin", required=True)
    destination = fields.Char(string="Destination", required=True)
    delivery_date = fields.Date(string="Delivery Date", required=True, default=fields.Date.context_today)
    carrier_name = fields.Char(string="Carrier")
    total_packages = fields.Integer(string="Total Packages", default=1)
    total_weight_kg = fields.Float(string="Total Weight (kg)", digits=(16, 2))
    received_by = fields.Char(string="Received By")
    discrepancy = fields.Boolean(string="Discrepancy Reported")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('total_packages')
    def _check_total_packages(self):
        for record in self:
            if (record.total_packages or 0) <= 0:
                raise ValidationError('Total packages must be greater than zero.')

    @api.constrains('total_weight_kg')
    def _check_total_weight_kg(self):
        for record in self:
            if (record.total_weight_kg or 0.0) < 0:
                raise ValidationError('Total weight cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_bons_de_livraison_delivery') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'dispatched'})

    def action_done(self):
        self.write({'state': 'delivered'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

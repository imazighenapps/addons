# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionEmplacementEntrepotLocation(models.Model):
    _name = 'logistique_gestion_emplacement_entrepot_location'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Warehouse Location'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('available', 'Available'), ('full', 'Full'), ('blocked', 'Blocked')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Location Code", required=True)
    warehouse = fields.Char(string="Warehouse", required=True)
    zone = fields.Char(string="Zone", required=True)
    aisle = fields.Char(string="Aisle")
    rack = fields.Char(string="Rack")
    level = fields.Char(string="Level")
    location_type = fields.Selection([('picking', 'Picking'), ('bulk', 'Bulk'), ('receiving', 'Receiving'), ('shipping', 'Shipping'), ('quarantine', 'Quarantine')], string="Location Type", required=True)
    max_pallets = fields.Integer(string="Max Pallets", required=True)
    current_pallets = fields.Integer(string="Current Pallets", default=0)
    occupancy_pct = fields.Float(string="Occupancy (%)", compute='_compute_occupancy_pct', store=True, digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('max_pallets', 'current_pallets')
    def _compute_occupancy_pct(self):
        for record in self:
            record.occupancy_pct = round((record.current_pallets / record.max_pallets * 100.0), 2) if record.max_pallets else 0.0

    @api.constrains('max_pallets')
    def _check_max_pallets(self):
        for record in self:
            if record.max_pallets is not None and record.max_pallets <= 0:
                raise ValidationError('Max pallets must be greater than zero.')

    @api.constrains('current_pallets')
    def _check_current_pallets(self):
        for record in self:
            if (record.current_pallets or 0) > (record.max_pallets or 0):
                raise ValidationError('Current pallets cannot exceed maximum capacity.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_emplacement_entrepot_location') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'available'})

    def action_done(self):
        self.write({'state': 'blocked'})

    def action_reset(self):
        self.write({'state': 'draft'})

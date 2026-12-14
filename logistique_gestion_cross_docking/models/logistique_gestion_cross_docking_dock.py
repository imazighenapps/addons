# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionCrossDockingDock(models.Model):
    _name = 'logistique_gestion_cross_docking_dock'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Dock'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('available', 'Available'), ('occupied', 'Occupied'), ('maintenance', 'Maintenance')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    dock_name = fields.Char(string="Dock Name", required=True)
    warehouse = fields.Char(string="Warehouse", required=True)
    dock_type = fields.Selection([('inbound', 'Inbound'), ('outbound', 'Outbound'), ('both', 'Both')], string="Dock Type", required=True)
    capacity_pallets = fields.Integer(string="Capacity (pallets)", required=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('capacity_pallets')
    def _check_capacity_pallets(self):
        for record in self:
            if record.capacity_pallets is not None and record.capacity_pallets <= 0:
                raise ValidationError('Capacity must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_cross_docking_dock') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'available'})

    def action_done(self):
        self.write({'state': 'maintenance'})

    def action_reset(self):
        self.write({'state': 'draft'})

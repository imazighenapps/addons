# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionQuaisDock(models.Model):
    _name = 'logistique_gestion_quais_dock'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Loading Dock'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('available', 'Available'), ('occupied', 'Occupied'), ('maintenance', 'Maintenance')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    dock_name = fields.Char(string="Dock Name", required=True)
    warehouse = fields.Char(string="Warehouse", required=True)
    direction = fields.Selection([('inbound', 'Inbound'), ('outbound', 'Outbound'), ('both', 'Both')], string="Direction", required=True)
    equipment = fields.Selection([('leveler', 'Leveler'), ('ramp', 'Ramp'), ('none', 'None')], string="Equipment")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('dock_name')
    def _check_dock_name(self):
        for record in self:
            if record.dock_name is not None and len(record.dock_name.strip()) < 2:
                raise ValidationError('Dock name must be at least 2 characters.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_quais_dock') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'available'})

    def action_done(self):
        self.write({'state': 'maintenance'})

    def action_reset(self):
        self.write({'state': 'draft'})

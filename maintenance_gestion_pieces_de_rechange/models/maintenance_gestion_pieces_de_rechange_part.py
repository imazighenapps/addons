# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionPiecesDeRechangePart(models.Model):
    _name = 'maintenance_gestion_pieces_de_rechange_part'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Spare Part'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('obsolete', 'Obsolete')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    part_name = fields.Char(string="Part Name", required=True, tracking=True)
    part_number = fields.Char(string="Part Number", required=True, index=True)
    equipment_name = fields.Char(string="Compatible Equipment")
    location = fields.Char(string="Storage Location")
    stock_qty = fields.Integer(string="Stock Quantity", required=True, default=0)
    min_qty = fields.Integer(string="Minimum Quantity", required=True, default=1)
    reorder_needed = fields.Boolean(string="Reorder Needed", compute='_compute_reorder_needed', store=True)
    lead_time_days = fields.Integer(string="Lead Time (days)", default=7)
    unit_cost = fields.Float(string="Unit Cost", digits=(16, 2))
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

    @api.constrains('lead_time_days')
    def _check_lead_time_days(self):
        for record in self:
            if (record.lead_time_days or 0) < 0:
                raise ValidationError('Lead time cannot be negative.')

    @api.constrains('unit_cost')
    def _check_unit_cost(self):
        for record in self:
            if (record.unit_cost or 0.0) < 0:
                raise ValidationError('Unit cost cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_pieces_de_rechange_part') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'obsolete'})

    def action_reset(self):
        self.write({'state': 'draft'})

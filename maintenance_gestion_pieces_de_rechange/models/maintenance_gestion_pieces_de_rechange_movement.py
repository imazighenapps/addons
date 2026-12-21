# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionPiecesDeRechangeMovement(models.Model):
    _name = 'maintenance_gestion_pieces_de_rechange_movement'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Stock Movement'
    _order = 'movement_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    part_id = fields.Many2one('maintenance_gestion_pieces_de_rechange_part', string="Spare Part", required=True, index=True, ondelete='restrict')
    movement_date = fields.Date(string="Movement Date", required=True, default=fields.Date.context_today)
    movement_type = fields.Selection([('in', 'Receipt'), ('out', 'Issue'), ('adjust', 'Adjustment')], string="Movement Type", required=True)
    quantity = fields.Integer(string="Quantity", required=True)
    reason = fields.Char(string="Reason")
    technician_id = fields.Many2one('res.users', string="Technician", ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('quantity')
    def _check_quantity(self):
        for record in self:
            if record.quantity is not None and record.quantity <= 0:
                raise ValidationError('Movement quantity must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_pieces_de_rechange_movement') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'done'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionQuaisBooking(models.Model):
    _name = 'logistique_gestion_quais_booking'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Dock Booking'
    _order = 'start_datetime desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('in_progress', 'In Progress'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    dock_id = fields.Many2one('logistique_gestion_quais_dock', string="Dock", required=True, index=True, ondelete='restrict')
    carrier_name = fields.Char(string="Carrier", required=True)
    vehicle_plate = fields.Char(string="Vehicle Plate")
    start_datetime = fields.Datetime(string="Start", required=True)
    end_datetime = fields.Datetime(string="End", required=True)
    pallet_count = fields.Integer(string="Pallet Count", default=0)
    operation_type = fields.Selection([('loading', 'Loading'), ('unloading', 'Unloading')], string="Operation Type", required=True)
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('end_datetime')
    def _check_end_datetime(self):
        for record in self:
            if record.start_datetime and record.end_datetime and record.end_datetime <= record.start_datetime:
                raise ValidationError('End time must be after start time.')

    @api.constrains('pallet_count')
    def _check_pallet_count(self):
        for record in self:
            if (record.pallet_count or 0) < 0:
                raise ValidationError('Pallet count cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_quais_booking') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

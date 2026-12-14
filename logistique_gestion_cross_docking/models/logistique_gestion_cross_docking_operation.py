# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionCrossDockingOperation(models.Model):
    _name = 'logistique_gestion_cross_docking_operation'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Cross-Dock Operation'
    _order = 'scheduled_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('in_progress', 'In Progress'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    scheduled_date = fields.Datetime(string="Scheduled Date/Time", required=True)
    dock_id = fields.Many2one('logistique_gestion_cross_docking_dock', string="Dock", required=True, ondelete='restrict')
    inbound_ref = fields.Char(string="Inbound Reference", required=True)
    outbound_ref = fields.Char(string="Outbound Reference", required=True)
    pallet_count = fields.Integer(string="Pallet Count", required=True)
    duration_minutes = fields.Integer(string="Duration (minutes)")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('pallet_count')
    def _check_pallet_count(self):
        for record in self:
            if record.pallet_count is not None and record.pallet_count <= 0:
                raise ValidationError('Pallet count must be greater than zero.')

    @api.constrains('duration_minutes')
    def _check_duration_minutes(self):
        for record in self:
            if (record.duration_minutes or 0) < 0:
                raise ValidationError('Duration cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_cross_docking_operation') or 'New'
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

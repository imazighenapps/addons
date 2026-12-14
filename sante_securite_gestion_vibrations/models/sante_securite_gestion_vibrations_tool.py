# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionVibrationsTool(models.Model):
    _name = 'sante_securite_gestion_vibrations_tool'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Vibrating Tool / Machine'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    tool_name = fields.Char(string="Tool / Machine Name", required=True)
    location = fields.Char(string="Location")
    vibration_type = fields.Selection([('hav', 'Hand-Arm (HAV)'), ('wbv', 'Whole-Body (WBV)')], string="Vibration Type", required=True)
    manufacturer_value = fields.Float(string="Manufacturer Vibration Value (m/s2)", digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('manufacturer_value')
    def _check_manufacturer_value(self):
        for record in self:
            if (record.manufacturer_value or 0.0) < 0:
                raise ValidationError('Vibration value cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_vibrations_tool') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

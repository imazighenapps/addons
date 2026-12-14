# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionTransporteursCarrier(models.Model):
    _name = 'logistique_gestion_transporteurs_carrier'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Carrier'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    carrier_name = fields.Char(string="Carrier Name", required=True, tracking=True)
    contact_name = fields.Char(string="Contact Name")
    phone = fields.Char(string="Phone")
    email = fields.Char(string="Email")
    mode = fields.Selection([('road', 'Road'), ('air', 'Air'), ('sea', 'Sea'), ('rail', 'Rail')], string="Transport Mode", required=True)
    active_contract = fields.Boolean(string="Active Contract", default=True)
    on_time_target_pct = fields.Float(string="On-Time Target (%)", default=95.0, digits=(16, 1))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('on_time_target_pct')
    def _check_on_time_target_pct(self):
        for record in self:
            if record.on_time_target_pct is not None and not (0.0 <= record.on_time_target_pct <= 100.0):
                raise ValidationError('On-time target must be between 0 and 100 percent.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_transporteurs_carrier') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

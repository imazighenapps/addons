# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionElectriqueInstallation(models.Model):
    _name = 'sante_securite_gestion_electrique_installation'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Electrical Installation'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    installation_name = fields.Char(string="Installation Name", required=True)
    location = fields.Char(string="Location", required=True)
    voltage_level = fields.Selection([('lv', 'Low Voltage (LV)'), ('hv', 'High Voltage (HV)')], string="Voltage Level", required=True)
    nominal_voltage_v = fields.Integer(string="Nominal Voltage (V)", required=True)
    last_verification_date = fields.Date(string="Last Verification Date")
    next_verification_date = fields.Date(string="Next Verification Date")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('nominal_voltage_v')
    def _check_nominal_voltage_v(self):
        for record in self:
            if record.nominal_voltage_v is not None and record.nominal_voltage_v <= 0:
                raise ValidationError('Nominal voltage must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_electrique_installation') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

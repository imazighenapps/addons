# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionReseauxDeChaleurSubstation(models.Model):
    _name = 'energie_gestion_reseaux_de_chaleur_substation'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Heat Substation'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('in_service', 'In Service'), ('maintenance', 'Maintenance'), ('offline', 'Offline')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    substation_name = fields.Char(string="Substation Name", required=True, tracking=True)
    site = fields.Char(string="Site", required=True)
    network_type = fields.Selection([('heating', 'Heating'), ('cooling', 'Cooling'), ('combined', 'Combined')], string="Network Type", required=True)
    supply_temp_c = fields.Float(string="Supply Temperature (C)", default=80.0, digits=(16, 1))
    return_temp_c = fields.Float(string="Return Temperature (C)", default=60.0, digits=(16, 1))
    contract_power_kw = fields.Float(string="Contract Power (kW)", digits=(16, 2))
    meter_id = fields.Char(string="Heat Meter ID")
    commissioning_date = fields.Date(string="Commissioning Date")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('return_temp_c')
    def _check_return_temp_c(self):
        for record in self:
            if record.supply_temp_c is not None and record.return_temp_c is not None and record.return_temp_c >= record.supply_temp_c:
                raise ValidationError('Return temperature must be lower than supply temperature.')

    @api.constrains('contract_power_kw')
    def _check_contract_power_kw(self):
        for record in self:
            if (record.contract_power_kw or 0.0) < 0:
                raise ValidationError('Contract power cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_reseaux_de_chaleur_substation') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'in_service'})

    def action_done(self):
        self.write({'state': 'offline'})

    def action_reset(self):
        self.write({'state': 'draft'})

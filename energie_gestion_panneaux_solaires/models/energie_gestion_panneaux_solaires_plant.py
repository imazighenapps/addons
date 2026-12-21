# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionPanneauxSolairesPlant(models.Model):
    _name = 'energie_gestion_panneaux_solaires_plant'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Solar Plant'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('operating', 'Operating'), ('maintenance', 'Maintenance'), ('offline', 'Offline')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    plant_name = fields.Char(string="Plant Name", required=True, tracking=True)
    site = fields.Char(string="Site", required=True)
    commissioning_date = fields.Date(string="Commissioning Date")
    installed_power_kwp = fields.Float(string="Installed Power (kWp)", required=True, digits=(16, 2))
    panel_count = fields.Integer(string="Panel Count", required=True)
    inverter_count = fields.Integer(string="Inverter Count", default=1)
    expected_annual_kwh = fields.Float(string="Expected Annual Production (kWh)", digits=(16, 2))
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('installed_power_kwp')
    def _check_installed_power_kwp(self):
        for record in self:
            if record.installed_power_kwp is not None and record.installed_power_kwp <= 0:
                raise ValidationError('Installed power must be greater than zero kWp.')

    @api.constrains('panel_count')
    def _check_panel_count(self):
        for record in self:
            if record.panel_count is not None and record.panel_count <= 0:
                raise ValidationError('Panel count must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_panneaux_solaires_plant') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'operating'})

    def action_done(self):
        self.write({'state': 'offline'})

    def action_reset(self):
        self.write({'state': 'draft'})

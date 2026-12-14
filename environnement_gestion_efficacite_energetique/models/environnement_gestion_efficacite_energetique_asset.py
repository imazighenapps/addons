# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionEfficaciteEnergetiqueAsset(models.Model):
    _name = 'environnement_gestion_efficacite_energetique_asset'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Energy Asset'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    asset_name = fields.Char(string="Asset Name", required=True)
    site = fields.Char(string="Site", required=True)
    energy_source = fields.Selection([('electricity', 'Electricity'), ('gas', 'Natural Gas'), ('fuel', 'Fuel Oil'), ('steam', 'Steam'), ('other', 'Other')], string="Energy Source", required=True)
    baseline_kwh = fields.Float(string="Baseline Consumption (kWh/year)", digits=(16, 2))
    target_kwh = fields.Float(string="Target Consumption (kWh/year)", digits=(16, 2))
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('baseline_kwh')
    def _check_baseline_kwh(self):
        for record in self:
            if (record.baseline_kwh or 0.0) < 0:
                raise ValidationError('Baseline consumption cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_efficacite_energetique_asset') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionEfficaciteEnergetiqueMeasure(models.Model):
    _name = 'environnement_gestion_efficacite_energetique_measure'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Energy Measure'
    _order = 'measure_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    asset_id = fields.Many2one('environnement_gestion_efficacite_energetique_asset', string="Asset", required=True, index=True, ondelete='restrict')
    measure_date = fields.Date(string="Measure Date", required=True, default=fields.Date.context_today)
    consumption_kwh = fields.Float(string="Consumption (kWh)", required=True, digits=(16, 2))
    production_unit = fields.Float(string="Production Units", digits=(16, 2))
    kwh_per_unit = fields.Float(string="kWh per Unit", compute='_compute_kwh_per_unit', store=True, digits=(16, 4))
    cost = fields.Float(string="Cost", digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('consumption_kwh', 'production_unit')
    def _compute_kwh_per_unit(self):
        for record in self:
            record.kwh_per_unit = round(record.consumption_kwh / record.production_unit, 4) if record.production_unit else 0.0

    @api.constrains('consumption_kwh')
    def _check_consumption_kwh(self):
        for record in self:
            if record.consumption_kwh is not None and record.consumption_kwh < 0:
                raise ValidationError('Consumption cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_efficacite_energetique_measure') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'validated'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

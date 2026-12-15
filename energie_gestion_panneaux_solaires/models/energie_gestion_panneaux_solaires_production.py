# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionPanneauxSolairesProduction(models.Model):
    _name = 'energie_gestion_panneaux_solaires_production'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Production Reading'
    _order = 'reading_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated'), ('disputed', 'Disputed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    plant_id = fields.Many2one('energie_gestion_panneaux_solaires_plant', string="Solar Plant", required=True, index=True, ondelete='restrict')
    reading_date = fields.Date(string="Reading Date", required=True, default=fields.Date.context_today)
    produced_kwh = fields.Float(string="Produced Energy (kWh)", required=True, digits=(16, 2))
    irradiation_kwh_m2 = fields.Float(string="Irradiation (kWh/m2)", digits=(16, 3))
    performance_ratio = fields.Float(string="Performance Ratio (%)", compute='_compute_performance_ratio', store=True, digits=(16, 2))
    self_consumed_kwh = fields.Float(string="Self-Consumed (kWh)", default=0.0, digits=(16, 2))
    exported_kwh = fields.Float(string="Exported (kWh)", default=0.0, digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.depends('produced_kwh', 'irradiation_kwh_m2', 'plant_id')
    def _compute_performance_ratio(self):
        for record in self:
            record.performance_ratio = round(min((record.produced_kwh / (record.irradiation_kwh_m2 * (record.plant_id.installed_power_kwp or 1.0)) * 100.0), 100.0), 2) if record.irradiation_kwh_m2 and record.plant_id.installed_power_kwp else 0.0

    @api.constrains('produced_kwh')
    def _check_produced_kwh(self):
        for record in self:
            if record.produced_kwh is not None and record.produced_kwh < 0:
                raise ValidationError('Produced energy cannot be negative.')

    @api.constrains('irradiation_kwh_m2')
    def _check_irradiation_kwh_m2(self):
        for record in self:
            if (record.irradiation_kwh_m2 or 0.0) < 0:
                raise ValidationError('Irradiation cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_panneaux_solaires_production') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'disputed'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

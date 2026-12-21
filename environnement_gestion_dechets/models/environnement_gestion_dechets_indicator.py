# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionDechetsIndicator(models.Model):
    _name = 'environnement_gestion_dechets_indicator'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Waste Indicator'
    _order = 'period desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    period = fields.Char(string="Period (YYYY-MM)", required=True)
    site = fields.Char(string="Site", required=True)
    total_waste_kg = fields.Float(string="Total Waste (kg)", required=True, digits=(16, 2))
    recovered_kg = fields.Float(string="Recovered Waste (kg)", default=0.0, digits=(16, 2))
    recovery_rate_pct = fields.Float(string="Recovery Rate (%)", compute='_compute_recovery_rate_pct', store=True, digits=(16, 2))
    hazardous_kg = fields.Float(string="Hazardous Waste (kg)", default=0.0, digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('total_waste_kg', 'recovered_kg')
    def _compute_recovery_rate_pct(self):
        for record in self:
            record.recovery_rate_pct = round((record.recovered_kg / record.total_waste_kg * 100.0), 2) if record.total_waste_kg else 0.0

    @api.constrains('recovered_kg')
    def _check_recovered_kg(self):
        for record in self:
            if (record.recovered_kg or 0.0) > (record.total_waste_kg or 0.0):
                raise ValidationError('Recovered waste cannot exceed total waste.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_dechets_indicator') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'validated'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionEfficaciteEnergetiqueAction(models.Model):
    _name = 'environnement_gestion_efficacite_energetique_action'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Efficiency Action'
    _order = 'planned_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    asset_id = fields.Many2one('environnement_gestion_efficacite_energetique_asset', string="Asset", ondelete='set null')
    action_name = fields.Char(string="Action Name", required=True)
    planned_date = fields.Date(string="Planned Date", required=True)
    expected_saving_kwh = fields.Float(string="Expected Saving (kWh/year)", digits=(16, 2))
    actual_saving_kwh = fields.Float(string="Actual Saving (kWh/year)", digits=(16, 2))
    investment_cost = fields.Float(string="Investment Cost", digits=(16, 2))
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('expected_saving_kwh')
    def _check_expected_saving_kwh(self):
        for record in self:
            if (record.expected_saving_kwh or 0.0) < 0:
                raise ValidationError('Expected saving cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_efficacite_energetique_action') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

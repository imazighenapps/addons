# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionPanneauxSolairesCleaning(models.Model):
    _name = 'energie_gestion_panneaux_solaires_cleaning'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Panel Cleaning'
    _order = 'planned_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    plant_id = fields.Many2one('energie_gestion_panneaux_solaires_plant', string="Solar Plant", required=True, index=True, ondelete='restrict')
    planned_date = fields.Date(string="Planned Date", required=True, default=fields.Date.context_today)
    done_date = fields.Date(string="Completion Date")
    cleaning_type = fields.Selection([('manual', 'Manual'), ('robotic', 'Robotic'), ('waterless', 'Waterless'), ('rain', 'Natural Rain Inspection')], string="Cleaning Type", required=True)
    soiling_rate_pct = fields.Float(string="Soiling Rate (%)", digits=(16, 2))
    water_used_l = fields.Float(string="Water Used (L)", default=0.0, digits=(16, 2))
    technician_id = fields.Many2one('res.users', string="Technician", ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('soiling_rate_pct')
    def _check_soiling_rate_pct(self):
        for record in self:
            if record.soiling_rate_pct is not None and not (0.0 <= record.soiling_rate_pct <= 100.0):
                raise ValidationError('Soiling rate must be between 0 and 100 percent.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_panneaux_solaires_cleaning') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

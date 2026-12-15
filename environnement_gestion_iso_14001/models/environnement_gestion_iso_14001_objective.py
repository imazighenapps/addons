# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionIso14001Objective(models.Model):
    _name = 'environnement_gestion_iso_14001_objective'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'EMS Objective'
    _order = 'target_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('in_progress', 'In Progress'), ('achieved', 'Achieved'), ('missed', 'Missed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    objective_name = fields.Char(string="Objective", required=True)
    aspect_id = fields.Many2one('environnement_gestion_iso_14001_aspect', string="Related Aspect", ondelete='set null')
    target_date = fields.Date(string="Target Date", required=True)
    indicator = fields.Char(string="Indicator", required=True)
    target_value = fields.Float(string="Target Value", digits=(16, 2))
    actual_value = fields.Float(string="Actual Value", digits=(16, 2))
    achievement_pct = fields.Float(string="Achievement (%)", compute='_compute_achievement_pct', store=True, digits=(16, 2))
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.depends('target_value', 'actual_value')
    def _compute_achievement_pct(self):
        for record in self:
            record.achievement_pct = round((record.actual_value / record.target_value * 100.0), 2) if record.target_value else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_iso_14001_objective') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'achieved'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionBiodiversiteAction(models.Model):
    _name = 'environnement_gestion_biodiversite_action'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Biodiversity Action'
    _order = 'planned_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    site_id = fields.Many2one('environnement_gestion_biodiversite_site', string="Site", required=True, index=True, ondelete='restrict')
    action_type = fields.Selection([('restoration', 'Restoration'), ('planting', 'Planting'), ('invasive_control', 'Invasive Species Control'), ('monitoring', 'Monitoring'), ('awareness', 'Awareness')], string="Action Type", required=True)
    planned_date = fields.Date(string="Planned Date", required=True)
    completion_date = fields.Date(string="Completion Date")
    budget = fields.Float(string="Budget", digits=(16, 2))
    progress_pct = fields.Float(string="Progress (%)", digits=(16, 1))
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('budget')
    def _check_budget(self):
        for record in self:
            if (record.budget or 0.0) < 0:
                raise ValidationError('Budget cannot be negative.')

    @api.constrains('progress_pct')
    def _check_progress_pct(self):
        for record in self:
            if record.progress_pct is not None and not (0.0 <= record.progress_pct <= 100.0):
                raise ValidationError('Progress must be between 0 and 100 percent.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_biodiversite_action') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

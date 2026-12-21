# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionEconomieCirculaireAction(models.Model):
    _name = 'environnement_gestion_economie_circulaire_action'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Circular Action'
    _order = 'planned_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    action_name = fields.Char(string="Action Name", required=True)
    strategy = fields.Selection([('reduce', 'Reduce'), ('reuse', 'Reuse'), ('repair', 'Repair'), ('recycle', 'Recycle'), ('ecodesign', 'Eco-design')], string="Strategy", required=True)
    planned_date = fields.Date(string="Planned Date", required=True)
    avoided_virgin_t = fields.Float(string="Avoided Virgin Material (t)", digits=(16, 3))
    cost_saving = fields.Float(string="Cost Saving", digits=(16, 2))
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('avoided_virgin_t')
    def _check_avoided_virgin_t(self):
        for record in self:
            if (record.avoided_virgin_t or 0.0) < 0:
                raise ValidationError('Avoided virgin material cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_economie_circulaire_action') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

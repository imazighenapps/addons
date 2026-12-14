# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionRejetsAtmospheriquesStack(models.Model):
    _name = 'environnement_gestion_rejets_atmospheriques_stack'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Emission Stack'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    stack_name = fields.Char(string="Stack Name", required=True)
    site = fields.Char(string="Site", required=True)
    process = fields.Char(string="Process", required=True)
    height_m = fields.Float(string="Height (m)", digits=(16, 2))
    flow_nm3_h = fields.Float(string="Flow Rate (Nm3/h)", digits=(16, 2))
    permit_reference = fields.Char(string="Permit Reference")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('height_m')
    def _check_height_m(self):
        for record in self:
            if (record.height_m or 0.0) < 0:
                raise ValidationError('Stack height cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_rejets_atmospheriques_stack') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

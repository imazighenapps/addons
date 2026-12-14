# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionDechetsStream(models.Model):
    _name = 'environnement_gestion_dechets_stream'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Waste Stream'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('suspended', 'Suspended')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    waste_name = fields.Char(string="Waste Name", required=True, tracking=True)
    waste_code = fields.Char(string="Waste Code (EWC)", required=True)
    waste_category = fields.Selection([('non_hazardous', 'Non-Hazardous'), ('hazardous', 'Hazardous'), ('inert', 'Inert'), ('weee', 'WEEE')], string="Waste Category", required=True)
    producer_site = fields.Char(string="Producer Site", required=True)
    storage_location = fields.Char(string="Storage Location")
    max_storage_days = fields.Integer(string="Max Storage Days", default=90)
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('max_storage_days')
    def _check_max_storage_days(self):
        for record in self:
            if (record.max_storage_days or 0) <= 0:
                raise ValidationError('Maximum storage days must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_dechets_stream') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'suspended'})

    def action_reset(self):
        self.write({'state': 'draft'})

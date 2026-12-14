# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionChaineDuFroidEnclosure(models.Model):
    _name = 'logistique_gestion_chaine_du_froid_enclosure'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Cold Enclosure'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('operating', 'Operating'), ('alarm', 'Alarm'), ('out_of_service', 'Out of Service')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    enclosure_name = fields.Char(string="Enclosure Name", required=True)
    location = fields.Char(string="Location", required=True)
    enclosure_type = fields.Selection([('cold_room', 'Cold Room'), ('freezer', 'Freezer'), ('refrigerated_truck', 'Refrigerated Truck'), ('display_case', 'Display Case')], string="Type", required=True)
    target_min_c = fields.Float(string="Target Min (C)", required=True, default=-20.0, digits=(16, 1))
    target_max_c = fields.Float(string="Target Max (C)", required=True, default=-5.0, digits=(16, 1))
    sensor_id = fields.Char(string="Sensor ID")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('target_max_c')
    def _check_target_max_c(self):
        for record in self:
            if record.target_min_c is not None and record.target_max_c is not None and record.target_max_c <= record.target_min_c:
                raise ValidationError('Target maximum temperature must be greater than target minimum.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_chaine_du_froid_enclosure') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'operating'})

    def action_done(self):
        self.write({'state': 'out_of_service'})

    def action_reset(self):
        self.write({'state': 'draft'})

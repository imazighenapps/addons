# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionTravailEnHauteurSite(models.Model):
    _name = 'sante_securite_gestion_travail_en_hauteur_site'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Work at Height Site'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    site_name = fields.Char(string="Site Name", required=True)
    location = fields.Char(string="Location", required=True)
    height_m = fields.Float(string="Height (m)", required=True, digits=(16, 2))
    access_type = fields.Selection([('ladder', 'Ladder'), ('scaffold', 'Scaffold'), ('mezzanine', 'Mezzanine'), ('roof', 'Roof'), ('platform', 'Platform')], string="Access Type", required=True)
    collective_protection = fields.Text(string="Collective Protection")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('height_m')
    def _check_height_m(self):
        for record in self:
            if record.height_m is not None and record.height_m <= 0:
                raise ValidationError('Height must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_travail_en_hauteur_site') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

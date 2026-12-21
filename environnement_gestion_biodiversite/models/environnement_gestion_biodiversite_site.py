# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionBiodiversiteSite(models.Model):
    _name = 'environnement_gestion_biodiversite_site'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Biodiversity Site'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('restored', 'Restored'), ('closed', 'Closed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    site_name = fields.Char(string="Site Name", required=True, tracking=True)
    location = fields.Char(string="Location", required=True)
    area_ha = fields.Float(string="Area (ha)", required=True, digits=(16, 3))
    habitat_type = fields.Selection([('forest', 'Forest'), ('wetland', 'Wetland'), ('grassland', 'Grassland'), ('urban', 'Urban'), ('coastal', 'Coastal')], string="Habitat Type", required=True)
    protection_status = fields.Selection([('none', 'None'), ('local', 'Local Protection'), ('national', 'National Protection'), ('natura2000', 'Natura 2000')], string="Protection Status")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('area_ha')
    def _check_area_ha(self):
        for record in self:
            if record.area_ha is not None and record.area_ha <= 0:
                raise ValidationError('Area must be greater than zero hectares.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_biodiversite_site') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionBiodiversiteObservation(models.Model):
    _name = 'environnement_gestion_biodiversite_observation'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Species Observation'
    _order = 'observation_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    site_id = fields.Many2one('environnement_gestion_biodiversite_site', string="Site", required=True, index=True, ondelete='restrict')
    observation_date = fields.Date(string="Observation Date", required=True, default=fields.Date.context_today)
    species_name = fields.Char(string="Species Name", required=True)
    species_group = fields.Selection([('flora', 'Flora'), ('bird', 'Bird'), ('mammal', 'Mammal'), ('insect', 'Insect'), ('amphibian', 'Amphibian'), ('other', 'Other')], string="Species Group", required=True)
    individual_count = fields.Integer(string="Individual Count", default=1)
    conservation_status = fields.Selection([('lc', 'Least Concern'), ('nt', 'Near Threatened'), ('vu', 'Vulnerable'), ('en', 'Endangered'), ('cr', 'Critically Endangered')], string="Conservation Status")
    observer_id = fields.Many2one('res.users', string="Observer", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('individual_count')
    def _check_individual_count(self):
        for record in self:
            if (record.individual_count or 0) < 0:
                raise ValidationError('Individual count cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_biodiversite_observation') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'validated'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

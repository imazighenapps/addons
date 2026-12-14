# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionRisquesProfessionnelsArea(models.Model):
    _name = 'sante_securite_gestion_risques_professionnels_area'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Work Area'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    area_name = fields.Char(string="Work Area", required=True)
    location = fields.Char(string="Location")
    manager_id = fields.Many2one('res.users', string="Manager", ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('area_name')
    def _check_area_name(self):
        for record in self:
            if record.area_name is not None and len(record.area_name.strip()) < 2:
                raise ValidationError('Area name must be at least 2 characters.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_risques_professionnels_area') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

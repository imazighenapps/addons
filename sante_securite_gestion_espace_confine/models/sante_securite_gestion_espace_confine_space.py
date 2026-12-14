# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionEspaceConfineSpace(models.Model):
    _name = 'sante_securite_gestion_espace_confine_space'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Confined Space'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    space_name = fields.Char(string="Space Name", required=True)
    location = fields.Char(string="Location", required=True)
    hazards = fields.Text(string="Known Hazards")
    atmosphere_test_required = fields.Boolean(string="Atmosphere Test Required", default=True)
    rescue_plan = fields.Text(string="Rescue Plan")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('space_name')
    def _check_space_name(self):
        for record in self:
            if record.space_name is not None and len(record.space_name.strip()) < 2:
                raise ValidationError('Space name must be at least 2 characters.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_espace_confine_space') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionPremiersSecoursKit(models.Model):
    _name = 'sante_securite_gestion_premiers_secours_kit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'First Aid Kit'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    kit_name = fields.Char(string="Kit Name", required=True)
    location = fields.Char(string="Location", required=True)
    last_check_date = fields.Date(string="Last Check Date")
    next_check_date = fields.Date(string="Next Check Date")
    status = fields.Selection([('ok', 'OK'), ('incomplete', 'Incomplete'), ('expired', 'Expired Items')], string="Status", required=True, default='ok')
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('kit_name')
    def _check_kit_name(self):
        for record in self:
            if record.kit_name is not None and len(record.kit_name.strip()) < 2:
                raise ValidationError('Kit name must be at least 2 characters.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_premiers_secours_kit') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

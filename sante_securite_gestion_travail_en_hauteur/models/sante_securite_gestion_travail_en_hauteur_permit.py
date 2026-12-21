# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionTravailEnHauteurPermit(models.Model):
    _name = 'sante_securite_gestion_travail_en_hauteur_permit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Height Work Permit'
    _order = 'work_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('authorized', 'Authorized'), ('in_progress', 'In Progress'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    site_id = fields.Many2one('sante_securite_gestion_travail_en_hauteur_site', string="Site", required=True, index=True, ondelete='restrict')
    work_date = fields.Date(string="Work Date", required=True, default=fields.Date.context_today)
    worker_name = fields.Char(string="Worker Name", required=True)
    harness_checked = fields.Boolean(string="Harness Checked")
    anchor_checked = fields.Boolean(string="Anchor Point Checked")
    weather_ok = fields.Boolean(string="Weather Conditions OK")
    supervisor_id = fields.Many2one('res.users', string="Supervisor", required=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('worker_name')
    def _check_worker_name(self):
        for record in self:
            if record.worker_name is not None and len(record.worker_name.strip()) < 2:
                raise ValidationError('Worker name must be at least 2 characters.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_travail_en_hauteur_permit') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'authorized'})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

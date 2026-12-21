# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionElectriquePermit(models.Model):
    _name = 'sante_securite_gestion_electrique_permit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Electrical Work Permit'
    _order = 'work_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('issued', 'Issued'), ('in_progress', 'In Progress'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    installation_id = fields.Many2one('sante_securite_gestion_electrique_installation', string="Installation", required=True, index=True, ondelete='restrict')
    work_date = fields.Date(string="Work Date", required=True, default=fields.Date.context_today)
    work_description = fields.Text(string="Work Description", required=True)
    authorization_level = fields.Selection([('b0', 'B0'), ('b1', 'B1'), ('b2', 'B2'), ('br', 'BR'), ('bc', 'BC'), ('h0', 'H0'), ('h1', 'H1'), ('h2', 'H2')], string="Authorization Level", required=True)
    lockout_applied = fields.Boolean(string="Lockout/Tagout Applied", help="Must be confirmed before work starts on live circuits.")
    worker_id = fields.Many2one('res.users', string="Worker", required=True, ondelete='restrict')
    supervisor_id = fields.Many2one('res.users', string="Supervisor", ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('work_description')
    def _check_work_description(self):
        for record in self:
            if record.work_description is not None and len(record.work_description.strip()) < 5:
                raise ValidationError('Work description must be at least 5 characters.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_electrique_permit') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'issued'})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

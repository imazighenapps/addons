# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionInterventionsWorklog(models.Model):
    _name = 'maintenance_gestion_interventions_worklog'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Intervention Worklog'
    _order = 'work_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    request_id = fields.Many2one('maintenance_gestion_interventions_request', string="Request", required=True, index=True, ondelete='cascade')
    work_date = fields.Date(string="Work Date", required=True, default=fields.Date.context_today)
    technician_id = fields.Many2one('res.users', string="Technician", default=lambda self: self.env.user, ondelete='set null')
    hours_spent = fields.Float(string="Hours Spent", required=True, digits=(16, 2))
    description = fields.Text(string="Work Description")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('hours_spent')
    def _check_hours_spent(self):
        for record in self:
            if record.hours_spent is not None and record.hours_spent <= 0:
                raise ValidationError('Hours spent must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_interventions_worklog') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'done'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionInterventionsRequest(models.Model):
    _name = 'maintenance_gestion_interventions_request'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Maintenance Request'
    _order = 'request_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('in_progress', 'In Progress'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    equipment_name = fields.Char(string="Equipment", required=True)
    request_date = fields.Date(string="Request Date", required=True, default=fields.Date.context_today)
    requested_by = fields.Many2one('res.users', string="Requested By", default=lambda self: self.env.user, ondelete='set null')
    priority = fields.Selection([('low', 'Low'), ('medium', 'Medium'), ('high', 'High'), ('urgent', 'Urgent')], string="Priority", required=True, default='medium')
    maintenance_type = fields.Selection([('corrective', 'Corrective'), ('preventive', 'Preventive'), ('improvement', 'Improvement')], string="Maintenance Type", required=True)
    failure_description = fields.Text(string="Failure Description")
    planned_date = fields.Date(string="Planned Date")
    technician_id = fields.Many2one('res.users', string="Technician", ondelete='set null')
    duration_hours = fields.Float(string="Duration (hours)", digits=(16, 2))
    cost = fields.Float(string="Cost", digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    resolution = fields.Text(string="Resolution")

    @api.constrains('duration_hours')
    def _check_duration_hours(self):
        for record in self:
            if (record.duration_hours or 0.0) < 0:
                raise ValidationError('Duration cannot be negative.')

    @api.constrains('cost')
    def _check_cost(self):
        for record in self:
            if (record.cost or 0.0) < 0:
                raise ValidationError('Cost cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_interventions_request') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

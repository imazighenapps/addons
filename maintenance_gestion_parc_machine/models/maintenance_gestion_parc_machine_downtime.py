# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionParcMachineDowntime(models.Model):
    _name = 'maintenance_gestion_parc_machine_downtime'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Machine Downtime'
    _order = 'start_datetime desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('open', 'Open'), ('closed', 'Closed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    machine_id = fields.Many2one('maintenance_gestion_parc_machine_machine', string="Machine", required=True, index=True, ondelete='restrict')
    start_datetime = fields.Datetime(string="Start", required=True)
    end_datetime = fields.Datetime(string="End")
    duration_hours = fields.Float(string="Duration (hours)", compute='_compute_duration_hours', store=True, digits=(16, 2))
    cause = fields.Selection([('breakdown', 'Breakdown'), ('setup', 'Setup'), ('maintenance', 'Planned Maintenance'), ('shortage', 'Material Shortage')], string="Cause", required=True)
    impact = fields.Selection([('none', 'No Production Impact'), ('partial', 'Partial'), ('full', 'Full Stop')], string="Impact")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('start_datetime', 'end_datetime')
    def _compute_duration_hours(self):
        for record in self:
            record.duration_hours = round((record.end_datetime - record.start_datetime).total_seconds() / 3600.0, 2) if record.start_datetime and record.end_datetime else 0.0

    @api.constrains('end_datetime')
    def _check_end_datetime(self):
        for record in self:
            if record.start_datetime and record.end_datetime and record.end_datetime < record.start_datetime:
                raise ValidationError('End time must not be before start time.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_parc_machine_downtime') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'open'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_reset(self):
        self.write({'state': 'draft'})

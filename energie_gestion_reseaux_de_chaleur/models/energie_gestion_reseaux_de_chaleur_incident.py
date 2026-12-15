# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionReseauxDeChaleurIncident(models.Model):
    _name = 'energie_gestion_reseaux_de_chaleur_incident'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Network Incident'
    _order = 'incident_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('open', 'Open'), ('resolved', 'Resolved'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    substation_id = fields.Many2one('energie_gestion_reseaux_de_chaleur_substation', string="Substation", required=True, index=True, ondelete='restrict')
    incident_date = fields.Datetime(string="Incident Date", required=True, default=fields.Datetime.now)
    incident_type = fields.Selection([('leak', 'Leak'), ('pressure_drop', 'Pressure Drop'), ('overheating', 'Overheating'), ('meter_fault', 'Meter Fault'), ('outage', 'Outage')], string="Incident Type", required=True)
    severity = fields.Selection([('low', 'Low'), ('medium', 'Medium'), ('high', 'High'), ('critical', 'Critical')], string="Severity", required=True)
    duration_hours = fields.Float(string="Duration (hours)", digits=(16, 2))
    resolved_date = fields.Datetime(string="Resolved Date")
    root_cause = fields.Text(string="Root Cause")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('duration_hours')
    def _check_duration_hours(self):
        for record in self:
            if (record.duration_hours or 0.0) < 0:
                raise ValidationError('Duration cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_reseaux_de_chaleur_incident') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'open'})

    def action_done(self):
        self.write({'state': 'resolved'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

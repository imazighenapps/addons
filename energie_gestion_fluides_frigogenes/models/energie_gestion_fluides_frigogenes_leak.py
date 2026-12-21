# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionFluidesFrigogenesLeak(models.Model):
    _name = 'energie_gestion_fluides_frigogenes_leak'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Refrigerant Leak Record'
    _order = 'detection_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Confirmed'), ('repaired', 'Repaired'), ('closed', 'Closed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    equipment_id = fields.Many2one('energie_gestion_fluides_frigogenes_equipment', string="Equipment", required=True, index=True, ondelete='restrict')
    detection_date = fields.Date(string="Detection Date", required=True, tracking=True, default=fields.Date.context_today)
    repair_date = fields.Date(string="Repair Date")
    leak_location = fields.Char(string="Leak Location", required=True)
    leaked_kg = fields.Float(string="Leaked Quantity (kg)", required=True, digits=(16, 3))
    recovered_kg = fields.Float(string="Recovered Quantity (kg)", default=0.0, digits=(16, 3))
    net_loss_kg = fields.Float(string="Net Loss (kg)", compute='_compute_net_loss_kg', store=True, digits=(16, 3))
    severity = fields.Selection([('minor', 'Minor'), ('major', 'Major'), ('critical', 'Critical')], string="Severity", required=True)
    cause = fields.Text(string="Root Cause")
    corrective_action = fields.Text(string="Corrective Action")
    technician_id = fields.Many2one('res.users', string="Technician", ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('leaked_kg', 'recovered_kg')
    def _compute_net_loss_kg(self):
        for record in self:
            record.net_loss_kg = max((record.leaked_kg or 0.0) - (record.recovered_kg or 0.0), 0.0)

    @api.constrains('leaked_kg')
    def _check_leaked_kg(self):
        for record in self:
            if record.leaked_kg is not None and record.leaked_kg < 0:
                raise ValidationError('Leaked quantity cannot be negative.')

    @api.constrains('recovered_kg')
    def _check_recovered_kg(self):
        for record in self:
            if (record.recovered_kg or 0.0) > (record.leaked_kg or 0.0):
                raise ValidationError('Recovered quantity cannot exceed leaked quantity.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_fluides_frigogenes_leak') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_reset(self):
        self.write({'state': 'draft'})

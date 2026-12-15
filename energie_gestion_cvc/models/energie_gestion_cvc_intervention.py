# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionCvcIntervention(models.Model):
    _name = 'energie_gestion_cvc_intervention'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'HVAC Intervention'
    _order = 'intervention_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Intervention Reference", required=True, tracking=True)
    unit_id = fields.Many2one('energie_gestion_cvc_unit', string="HVAC Unit", required=True, ondelete='restrict')
    intervention_type = fields.Selection([('preventive', 'Preventive Maintenance'), ('corrective', 'Corrective Maintenance'), ('filter_change', 'Filter Change'), ('refrigerant_top_up', 'Refrigerant Top-Up'), ('coil_cleaning', 'Coil Cleaning'), ('control_calibration', 'Control Calibration'), ('breakdown', 'Breakdown')], string="Intervention Type")
    intervention_date = fields.Date(string="Intervention Date", required=True, default=fields.Date.context_today)
    technician_id = fields.Many2one('res.users', string="Technician", ondelete='set null')
    duration_hours = fields.Float(string="Duration (hours)", digits=(16, 2))
    filter_changed = fields.Boolean(string="Filter Changed", default=False)
    refrigerant_added_kg = fields.Float(string="Refrigerant Added (kg)", digits=(16, 2))
    measured_supply_temp_c = fields.Float(string="Measured Supply Temperature (°C)", digits=(16, 1))
    result = fields.Selection([('pass', 'Pass'), ('pass_with_remarks', 'Pass with Remarks'), ('follow_up', 'Follow-Up Required'), ('fail', 'Fail')], string="Result")
    next_due_date = fields.Date(string="Next Due Date")
    leak_suspected = fields.Boolean(string="Leak Suspected", help="A top-up above 0.5 kg on a sealed circuit points to an active leak.", compute='_compute_leak_suspected', store=True)
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('refrigerant_added_kg')
    def _compute_leak_suspected(self):
        for record in self:
            record.leak_suspected = record.refrigerant_added_kg > 0.5

    @api.constrains('refrigerant_added_kg')
    def _check_refrigerant_added_kg(self):
        for record in self:
            if record.refrigerant_added_kg < 0:
                raise ValidationError('Added refrigerant quantity cannot be negative.')

    @api.constrains('next_due_date')
    def _check_next_due_date(self):
        for record in self:
            if record.next_due_date and record.intervention_date and record.next_due_date < record.intervention_date:
                raise ValidationError('The next due date cannot be before the intervention date.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_cvc_intervention') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

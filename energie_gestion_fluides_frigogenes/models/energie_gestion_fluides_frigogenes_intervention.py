# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionFluidesFrigogenesIntervention(models.Model):
    _name = 'energie_gestion_fluides_frigogenes_intervention'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Refrigerant Intervention'
    _order = 'intervention_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    equipment_id = fields.Many2one('energie_gestion_fluides_frigogenes_equipment', string="Equipment", required=True, index=True, ondelete='restrict')
    intervention_type = fields.Selection([('charge', 'Charge'), ('recovery', 'Recovery'), ('leak_test', 'Leak Test'), ('maintenance', 'Maintenance'), ('decommission', 'Decommission')], string="Intervention Type", required=True)
    intervention_date = fields.Date(string="Intervention Date", required=True, default=fields.Date.context_today)
    technician_id = fields.Many2one('res.users', string="Technician", default=lambda self: self.env.user, ondelete='set null')
    quantity_added_kg = fields.Float(string="Quantity Added (kg)", default=0.0, digits=(16, 3))
    quantity_recovered_kg = fields.Float(string="Quantity Recovered (kg)", default=0.0, digits=(16, 3))
    leak_detected = fields.Boolean(string="Leak Detected")
    certificate_number = fields.Char(string="Certificate Number")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('quantity_added_kg')
    def _check_quantity_added_kg(self):
        for record in self:
            if (record.quantity_added_kg or 0.0) < 0:
                raise ValidationError('Quantity added cannot be negative.')

    @api.constrains('quantity_recovered_kg')
    def _check_quantity_recovered_kg(self):
        for record in self:
            if (record.quantity_recovered_kg or 0.0) < 0:
                raise ValidationError('Quantity recovered cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_fluides_frigogenes_intervention') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

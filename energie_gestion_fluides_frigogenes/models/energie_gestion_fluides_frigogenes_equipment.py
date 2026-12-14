# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionFluidesFrigogenesEquipment(models.Model):
    _name = 'energie_gestion_fluides_frigogenes_equipment'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Refrigerant Equipment'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('in_service', 'In Service'), ('leak_detected', 'Leak Detected'), ('decommissioned', 'Decommissioned')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    equipment_name = fields.Char(string="Equipment Name", required=True, tracking=True)
    location = fields.Char(string="Location", required=True)
    refrigerant_type = fields.Selection([('r410a', 'R-410A'), ('r134a', 'R-134A'), ('r32', 'R-32'), ('r407c', 'R-407C'), ('r744', 'R-744 (CO2)'), ('r290', 'R-290 (Propane)')], string="Refrigerant Type", required=True)
    gwp = fields.Integer(string="GWP (kg CO2e/kg)", required=True, help="Global warming potential of the refrigerant.")
    nominal_charge_kg = fields.Float(string="Nominal Charge (kg)", required=True, digits=(16, 3))
    current_charge_kg = fields.Float(string="Current Charge (kg)", digits=(16, 3))
    co2_equivalent_t = fields.Float(string="CO2 Equivalent (tCO2e)", compute='_compute_co2_equivalent_t', store=True, digits=(16, 3))
    leak_test_frequency_months = fields.Integer(string="Leak Test Frequency (months)", required=True, default=12)
    last_leak_test_date = fields.Date(string="Last Leak Test Date")
    next_leak_test_date = fields.Date(string="Next Leak Test Date", tracking=True)
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.depends('gwp', 'current_charge_kg')
    def _compute_co2_equivalent_t(self):
        for record in self:
            record.co2_equivalent_t = round((record.gwp or 0.0) * (record.current_charge_kg or 0.0) / 1000.0, 4)

    @api.constrains('nominal_charge_kg')
    def _check_nominal_charge_kg(self):
        for record in self:
            if record.nominal_charge_kg is not None and record.nominal_charge_kg <= 0:
                raise ValidationError('Nominal charge must be greater than zero.')

    @api.constrains('leak_test_frequency_months')
    def _check_leak_test_frequency_months(self):
        for record in self:
            if record.leak_test_frequency_months is not None and record.leak_test_frequency_months <= 0:
                raise ValidationError('Leak test frequency must be greater than zero months.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_fluides_frigogenes_equipment') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'in_service'})

    def action_done(self):
        self.write({'state': 'decommissioned'})

    def action_reset(self):
        self.write({'state': 'draft'})

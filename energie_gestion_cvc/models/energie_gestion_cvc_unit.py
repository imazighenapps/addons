# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionCvcUnit(models.Model):
    _name = 'energie_gestion_cvc_unit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'HVAC Unit'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('operating', 'Operating'), ('standby', 'Standby'), ('maintenance', 'Under Maintenance'), ('faulty', 'Faulty'), ('decommissioned', 'Decommissioned')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Unit Tag", required=True, tracking=True, help="Equipment tag from the technical room drawings, for example CTA-R1.")
    unit_type = fields.Selection([('split', 'Split System'), ('vrf', 'VRF System'), ('chiller', 'Chiller'), ('ahu', 'Air Handling Unit'), ('rooftop', 'Rooftop Unit'), ('fan_coil', 'Fan Coil'), ('boiler', 'Boiler'), ('heat_pump', 'Heat Pump'), ('cooling_tower', 'Cooling Tower')], string="Unit Type")
    function = fields.Selection([('heating', 'Heating'), ('cooling', 'Cooling'), ('ventilation', 'Ventilation'), ('dehumidification', 'Dehumidification'), ('combined', 'Heating and Cooling')], string="Function")
    building = fields.Char(string="Building", help="Building or zone served by the unit.")
    cooling_capacity_kw = fields.Float(string="Cooling Capacity (kW)", digits=(16, 1))
    heating_capacity_kw = fields.Float(string="Heating Capacity (kW)", digits=(16, 1))
    refrigerant_type = fields.Selection([('none', 'No Refrigerant'), ('r410a', 'R-410A'), ('r32', 'R-32'), ('r134a', 'R-134a'), ('r290', 'R-290'), ('r744', 'R-744 (CO2)'), ('r717', 'R-717 (Ammonia)'), ('r454b', 'R-454B')], string="Refrigerant")
    refrigerant_charge_kg = fields.Float(string="Refrigerant Charge (kg)", help="Nameplate charge, used for leak checks and F-Gas declarations.", digits=(16, 2))
    setpoint_cooling_c = fields.Float(string="Cooling Setpoint (°C)", default=24.0, digits=(16, 1))
    setpoint_heating_c = fields.Float(string="Heating Setpoint (°C)", default=20.0, help="Heating setpoint must keep a dead band below the cooling setpoint.", digits=(16, 1))
    seer = fields.Float(string="Seasonal Efficiency (SEER)", help="Seasonal energy efficiency ratio. Below 3.0 the unit is a replacement candidate.", digits=(16, 2))
    last_maintenance_date = fields.Date(string="Last Maintenance")
    next_maintenance_date = fields.Date(string="Next Maintenance")
    charge_ratio_kg_kw = fields.Float(string="Charge Ratio (kg per kW)", help="Refrigerant charge per kW of cooling capacity, a quick tightness indicator.", compute='_compute_charge_ratio_kg_kw', store=True, digits=(16, 3))
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('refrigerant_charge_kg', 'cooling_capacity_kw')
    def _compute_charge_ratio_kg_kw(self):
        for record in self:
            record.charge_ratio_kg_kw = round(record.refrigerant_charge_kg / record.cooling_capacity_kw, 3) if record.cooling_capacity_kw else 0.0

    @api.constrains('cooling_capacity_kw')
    def _check_cooling_capacity_kw(self):
        for record in self:
            if record.cooling_capacity_kw < 0:
                raise ValidationError('Cooling capacity cannot be negative.')

    @api.constrains('setpoint_heating_c')
    def _check_setpoint_heating_c(self):
        for record in self:
            if record.setpoint_heating_c > record.setpoint_cooling_c:
                raise ValidationError('Heating setpoint must stay below the cooling setpoint.')

    @api.constrains('next_maintenance_date')
    def _check_next_maintenance_date(self):
        for record in self:
            if record.next_maintenance_date and record.last_maintenance_date and record.next_maintenance_date < record.last_maintenance_date:
                raise ValidationError('Next maintenance must be scheduled after the last maintenance.')

    def action_confirm(self):
        self.write({'state': 'operating'})

    def action_done(self):
        self.write({'state': 'decommissioned'})

    def action_reset(self):
        self.write({'state': 'draft'})

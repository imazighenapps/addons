# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionVibrationsExposure(models.Model):
    _name = 'sante_securite_gestion_vibrations_exposure'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Vibration Exposure'
    _order = 'assessment_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('assessed', 'Assessed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    tool_id = fields.Many2one('sante_securite_gestion_vibrations_tool', string="Tool / Machine", required=True, index=True, ondelete='restrict')
    assessment_date = fields.Date(string="Assessment Date", required=True, default=fields.Date.context_today)
    employee_name = fields.Char(string="Employee", required=True)
    exposure_hours = fields.Float(string="Daily Exposure (hours)", required=True, digits=(16, 2))
    a8_ms2 = fields.Float(string="A(8) (m/s2)", required=True, digits=(16, 3))
    exposure_level = fields.Selection([('below', 'Below Action Value'), ('action', 'Above Action Value'), ('limit', 'Above Limit Value')], string="Exposure Level", compute='_compute_exposure_level', store=True)
    action_required = fields.Boolean(string="Action Required", compute='_compute_action_required', store=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.depends('a8_ms2', 'tool_id')
    def _compute_exposure_level(self):
        for record in self:
            record.exposure_level = (('limit' if record.a8_ms2 >= 5.0 else ('action' if record.a8_ms2 >= 2.5 else 'below')) if (record.tool_id.vibration_type == 'hav') else ('limit' if record.a8_ms2 >= 1.15 else ('action' if record.a8_ms2 >= 0.5 else 'below')))

    @api.depends('a8_ms2', 'tool_id')
    def _compute_action_required(self):
        for record in self:
            record.action_required = bool(record.tool_id and ((record.tool_id.vibration_type == 'hav' and record.a8_ms2 >= 2.5) or (record.tool_id.vibration_type == 'wbv' and record.a8_ms2 >= 0.5)))

    @api.constrains('exposure_hours')
    def _check_exposure_hours(self):
        for record in self:
            if record.exposure_hours is not None and not (0.0 <= record.exposure_hours <= 24.0):
                raise ValidationError('Exposure hours must be between 0 and 24.')

    @api.constrains('a8_ms2')
    def _check_a8_ms2(self):
        for record in self:
            if record.a8_ms2 is not None and record.a8_ms2 < 0:
                raise ValidationError('A(8) value cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_vibrations_exposure') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'assessed'})

    def action_done(self):
        self.write({'state': 'assessed'})

    def action_reset(self):
        self.write({'state': 'draft'})

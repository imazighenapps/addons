# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionIso9001Objective(models.Model):
    _name = 'qualite_gestion_iso_9001_objective'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Quality Objective'
    _order = 'due_date,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Active'), ('done', 'Achieved'), ('cancelled', 'Missed')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Objective", required=True, tracking=True, help="Measurable objective, for example reduce customer complaints.", size=128)
    process_id = fields.Many2one('qualite_gestion_iso_9001_process', string="Process", required=True, index=True, ondelete='cascade')
    target_value = fields.Float(string="Target Value", required=True, digits=(16, 2))
    actual_value = fields.Float(string="Actual Value", default=0.0, digits=(16, 2))
    unit = fields.Selection([('percent', 'Percent'), ('ppm', 'Parts Per Million'), ('days', 'Days'), ('hours', 'Hours'), ('units', 'Units'), ('index', 'Index')], string="Unit", required=True, default='percent')
    period = fields.Selection([('month', 'Month'), ('quarter', 'Quarter'), ('semester', 'Semester'), ('year', 'Year')], string="Measurement Period", required=True, default='quarter')
    due_date = fields.Date(string="Review Deadline", tracking=True)
    owner_id = fields.Many2one('res.users', string="Objective Owner", ondelete='set null')
    achievement_rate = fields.Float(string="Achievement Rate (%)", compute='_compute_achievement_rate', store=True, digits=(16, 1))
    is_achieved = fields.Boolean(string="Target Reached", compute='_compute_is_achieved', store=True)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('target_value', 'actual_value')
    def _compute_achievement_rate(self):
        for record in self:
            record.achievement_rate = round(100.0 * record.actual_value / record.target_value, 1) if record.target_value else 0.0

    @api.depends('target_value', 'actual_value')
    def _compute_is_achieved(self):
        for record in self:
            record.is_achieved = bool(record.target_value) and record.actual_value >= record.target_value

    @api.constrains('target_value')
    def _check_target_value(self):
        for record in self:
            if record.target_value <= 0:
                raise ValidationError('The target value must be greater than zero.')

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionIso9001Process(models.Model):
    _name = 'qualite_gestion_iso_9001_process'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'QMS Process'
    _order = 'process_code,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Active'), ('done', 'Reviewed'), ('cancelled', 'Retired')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Process Name", required=True, tracking=True, size=128)
    process_code = fields.Char(string="Process Code", required=True, index=True, help="Internal code used in the process map, for example P-04.", size=16)
    process_type = fields.Selection([('management', 'Management Process'), ('core', 'Core Process'), ('support', 'Support Process'), ('outsourced', 'Outsourced Process')], string="Process Type", required=True, default='core')
    process_owner_id = fields.Many2one('res.users', string="Process Owner", required=True, ondelete='restrict')
    maturity_level = fields.Selection([('initial', 'Initial'), ('repeatable', 'Repeatable'), ('defined', 'Defined'), ('managed', 'Managed'), ('optimized', 'Optimized')], string="Maturity Level", default='defined')
    risk_rating = fields.Selection([('low', 'Low'), ('medium', 'Medium'), ('high', 'High'), ('critical', 'Critical')], string="Risk Rating", default='low')
    risk_opportunity_note = fields.Text(string="Risk and Opportunity Assessment")
    critical_process = fields.Boolean(string="Critical Process")
    objective_ids = fields.One2many('qualite_gestion_iso_9001_objective', 'process_id', string="Quality Objectives")
    objective_count = fields.Integer(string="Objectives", compute='_compute_objective_count', store=True)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('objective_ids')
    def _compute_objective_count(self):
        for record in self:
            record.objective_count = len(record.objective_ids)

    @api.constrains('maturity_level')
    def _check_maturity_level(self):
        for record in self:
            if record.critical_process and record.maturity_level == 'initial':
                raise ValidationError('A process flagged as critical cannot remain at the initial maturity level.')

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

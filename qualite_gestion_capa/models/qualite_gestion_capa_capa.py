# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionCapaCapa(models.Model):
    _name = 'qualite_gestion_capa_capa'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'CAPA Record'
    _order = 'due_date,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'In Progress'), ('done', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    source = fields.Selection([('internal_audit', 'Internal Audit'), ('customer_complaint', 'Customer Complaint'), ('nonconformity', 'Non-Conformity'), ('supplier_issue', 'Supplier Issue'), ('management_review', 'Management Review'), ('risk_assessment', 'Risk Assessment'), ('process_deviation', 'Process Deviation'), ('regulatory_inspection', 'Regulatory Inspection')], string="Trigger Source", required=True, default='internal_audit')
    capa_type = fields.Selection([('corrective', 'Corrective'), ('preventive', 'Preventive'), ('both', 'Corrective and Preventive')], string="CAPA Type", required=True, default='corrective')
    problem_statement = fields.Text(string="Problem Statement", required=True, tracking=True, help="Facts only: what happened, where, when and how much.")
    root_cause_category = fields.Selection([('manpower', 'Manpower'), ('machine', 'Machine'), ('material', 'Material'), ('method', 'Method'), ('measurement', 'Measurement'), ('environment', 'Environment')], string="Root Cause Category (5M)", required=True)
    root_cause_analysis = fields.Text(string="Root Cause Analysis", help="Ishikawa branches or the 5 Why chain that leads to the retained root cause.")
    corrective_action = fields.Text(string="Retained Action")
    due_date = fields.Date(string="Action Due Date", tracking=True)
    effectiveness_check_date = fields.Date(string="Effectiveness Check Date")
    effectiveness_result = fields.Selection([('pending', 'Pending'), ('effective', 'Effective'), ('partially_effective', 'Partially Effective'), ('not_effective', 'Not Effective')], string="Effectiveness Result", default='pending')
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="CAPA Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('effectiveness_check_date')
    def _check_effectiveness_check_date(self):
        for record in self:
            if record.effectiveness_check_date and record.due_date and record.effectiveness_check_date < record.due_date:
                raise ValidationError('The effectiveness check must be scheduled after the action due date.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_capa_capa') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

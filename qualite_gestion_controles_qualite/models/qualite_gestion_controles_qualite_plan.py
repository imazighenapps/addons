# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionControlesQualitePlan(models.Model):
    _name = 'qualite_gestion_controles_qualite_plan'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Control Plan'
    _order = 'product_reference,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Active'), ('done', 'Obsolete'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    product_reference = fields.Char(string="Item Reference", required=True, index=True, tracking=True, size=64)
    control_stage = fields.Selection([('incoming', 'Incoming Inspection'), ('in_process', 'In-Process Control'), ('final', 'Final Inspection'), ('pre_delivery', 'Pre-Delivery Check'), ('requalification', 'Periodic Requalification')], string="Control Stage", required=True, default='in_process')
    sampling_frequency = fields.Selection([('every_unit', 'Every Unit'), ('every_lot', 'Every Lot'), ('hourly', 'Hourly'), ('per_shift', 'Per Shift'), ('daily', 'Daily'), ('weekly', 'Weekly'), ('monthly', 'Monthly')], string="Sampling Frequency", required=True, default='every_lot')
    aql_level = fields.Selection([('0.65', 'AQL 0.65'), ('1.0', 'AQL 1.0'), ('1.5', 'AQL 1.5'), ('2.5', 'AQL 2.5'), ('4.0', 'AQL 4.0')], string="AQL Level", default='1.0')
    sample_size = fields.Integer(string="Sample Size", default=5)
    point_ids = fields.One2many('qualite_gestion_controles_qualite_point', 'plan_id', string="Control Points")
    revision = fields.Char(string="Plan Revision", default='A', size=8)
    effective_date = fields.Date(string="Effective Date", default=fields.Date.context_today)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Plan Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('sample_size')
    def _check_sample_size(self):
        for record in self:
            if record.sample_size < 1:
                raise ValidationError('The sample size must be at least one unit.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_controles_qualite_plan') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

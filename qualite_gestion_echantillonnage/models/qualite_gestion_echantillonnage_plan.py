# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionEchantillonnagePlan(models.Model):
    _name = 'qualite_gestion_echantillonnage_plan'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Sampling Plan'
    _order = 'aql,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Active'), ('done', 'Superseded'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    standard = fields.Selection([('iso_2859_1', 'ISO 2859-1'), ('ansi_z1_4', 'ANSI/ASQ Z1.4'), ('mil_std_105e', 'MIL-STD-105E'), ('internal_plan', 'Internal Plan')], string="Sampling Standard", required=True, default='iso_2859_1')
    inspection_level = fields.Selection([('general_i', 'General I'), ('general_ii', 'General II'), ('general_iii', 'General III'), ('special_s1', 'Special S-1'), ('special_s2', 'Special S-2'), ('special_s3', 'Special S-3'), ('special_s4', 'Special S-4')], string="Inspection Level", required=True, default='general_ii')
    lot_size_min = fields.Integer(string="Minimum Lot Size", required=True, default=1)
    lot_size_max = fields.Integer(string="Maximum Lot Size", required=True, default=500)
    aql = fields.Selection([('0.065', 'AQL 0.065'), ('0.10', 'AQL 0.10'), ('0.15', 'AQL 0.15'), ('0.25', 'AQL 0.25'), ('0.40', 'AQL 0.40'), ('0.65', 'AQL 0.65'), ('1.0', 'AQL 1.0'), ('1.5', 'AQL 1.5'), ('2.5', 'AQL 2.5'), ('4.0', 'AQL 4.0'), ('6.5', 'AQL 6.5')], string="AQL", required=True, default='1.0')
    sample_size = fields.Integer(string="Sample Size", required=True, default=50)
    acceptance_number = fields.Integer(string="Acceptance Number (Ac)", required=True, default=1)
    rejection_number = fields.Integer(string="Rejection Number (Re)", required=True, default=2)
    sample_ratio = fields.Float(string="Sample Ratio (%)", compute='_compute_sample_ratio', store=True, digits=(16, 2))
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Plan Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('sample_size', 'lot_size_max')
    def _compute_sample_ratio(self):
        for record in self:
            record.sample_ratio = round(100.0 * record.sample_size / record.lot_size_max, 2) if record.lot_size_max else 0.0

    @api.constrains('lot_size_min')
    def _check_lot_size_min(self):
        for record in self:
            if record.lot_size_min >= record.lot_size_max:
                raise ValidationError('The minimum lot size must be smaller than the maximum lot size.')

    @api.constrains('sample_size')
    def _check_sample_size(self):
        for record in self:
            if record.sample_size > record.lot_size_max:
                raise ValidationError('The sample size cannot exceed the maximum lot size.')

    @api.constrains('rejection_number')
    def _check_rejection_number(self):
        for record in self:
            if record.rejection_number <= record.acceptance_number:
                raise ValidationError('The rejection number must be greater than the acceptance number.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_echantillonnage_plan') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

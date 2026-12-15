# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionControlesQualiteResult(models.Model):
    _name = 'qualite_gestion_controles_qualite_result'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Control Result'
    _order = 'control_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Recorded'), ('done', 'Validated'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    point_id = fields.Many2one('qualite_gestion_controles_qualite_point', string="Control Point", required=True, index=True, ondelete='cascade')
    control_date = fields.Datetime(string="Control Date", required=True, default=fields.Datetime.now)
    lot_reference = fields.Char(string="Lot / Serial Number", index=True, size=64)
    measured_value = fields.Float(string="Measured Value", required=True, digits=(16, 3))
    operator_id = fields.Many2one('res.users', string="Inspector", ondelete='set null')
    verdict = fields.Selection([('in_tolerance', 'In Tolerance'), ('out_of_tolerance', 'Out of Tolerance')], string="Verdict", compute='_compute_verdict', store=True)
    deviation = fields.Float(string="Deviation from Nominal", compute='_compute_deviation', store=True, digits=(16, 3))
    action_taken = fields.Text(string="Action Taken")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Recorded By", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('measured_value', 'point_id')
    def _compute_verdict(self):
        for record in self:
            record.verdict = 'in_tolerance' if record.point_id.lower_tolerance <= record.measured_value <= record.point_id.upper_tolerance else 'out_of_tolerance'

    @api.depends('measured_value', 'point_id')
    def _compute_deviation(self):
        for record in self:
            record.deviation = round(record.measured_value - record.point_id.nominal_value, 3)

    @api.constrains('action_taken')
    def _check_action_taken(self):
        for record in self:
            if record.verdict == 'out_of_tolerance' and not record.action_taken:
                raise ValidationError('An out-of-tolerance result requires the action taken to be documented.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_controles_qualite_result') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

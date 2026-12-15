# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionControlesQualitePoint(models.Model):
    _name = 'qualite_gestion_controles_qualite_point'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Control Point'
    _order = 'plan_id,  characteristic'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Active'), ('done', 'Retired'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    plan_id = fields.Many2one('qualite_gestion_controles_qualite_plan', string="Control Plan", required=True, index=True, ondelete='cascade')
    characteristic = fields.Char(string="Characteristic", required=True, tracking=True, help="Measured or checked characteristic, for example outer diameter or surface finish.", size=128)
    characteristic_type = fields.Selection([('dimensional', 'Dimensional'), ('visual', 'Visual'), ('functional', 'Functional'), ('electrical', 'Electrical'), ('chemical', 'Chemical'), ('weight', 'Weight'), ('surface', 'Surface Finish')], string="Characteristic Type", required=True, default='dimensional')
    nominal_value = fields.Float(string="Nominal Value", default=0.0, digits=(16, 3))
    lower_tolerance = fields.Float(string="Lower Tolerance (Min)", default=0.0, digits=(16, 3))
    upper_tolerance = fields.Float(string="Upper Tolerance (Max)", default=0.0, digits=(16, 3))
    unit_of_measure = fields.Selection([('mm', 'Millimetre'), ('cm', 'Centimetre'), ('m', 'Metre'), ('g', 'Gram'), ('kg', 'Kilogram'), ('ml', 'Millilitre'), ('l', 'Litre'), ('deg_c', 'Degree Celsius'), ('bar', 'Bar'), ('n_m', 'Newton Metre'), ('percent', 'Percent'), ('ppm', 'Parts Per Million')], string="Unit", default='mm')
    is_critical = fields.Boolean(string="Critical to Quality")
    gauge = fields.Char(string="Measuring Device", help="Gauge, calliper or analyser used for this characteristic.", size=64)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Point Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('lower_tolerance')
    def _check_lower_tolerance(self):
        for record in self:
            if record.lower_tolerance > record.upper_tolerance:
                raise ValidationError('The lower tolerance cannot be greater than the upper tolerance.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_controles_qualite_point') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

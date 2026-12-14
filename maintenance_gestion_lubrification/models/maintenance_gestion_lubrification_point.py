# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionLubrificationPoint(models.Model):
    _name = 'maintenance_gestion_lubrification_point'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Lubrication Point'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('inactive', 'Inactive')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    equipment_name = fields.Char(string="Equipment", required=True)
    point_name = fields.Char(string="Lubrication Point", required=True)
    lubricant = fields.Char(string="Lubricant", required=True)
    method = fields.Selection([('grease', 'Grease Gun'), ('oil', 'Oil'), ('spray', 'Spray'), ('automatic', 'Automatic')], string="Method", required=True)
    quantity_ml = fields.Float(string="Quantity (ml)", digits=(16, 1))
    frequency_days = fields.Integer(string="Frequency (days)", required=True)
    last_lubrication_date = fields.Date(string="Last Lubrication Date")
    next_lubrication_date = fields.Date(string="Next Lubrication Date", compute='_compute_next_lubrication_date', store=True)
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('last_lubrication_date', 'frequency_days')
    def _compute_next_lubrication_date(self):
        for record in self:
            record.next_lubrication_date = (record.last_lubrication_date + __import__('datetime').timedelta(days=record.frequency_days)) if record.last_lubrication_date and record.frequency_days else False

    @api.constrains('quantity_ml')
    def _check_quantity_ml(self):
        for record in self:
            if (record.quantity_ml or 0.0) <= 0:
                raise ValidationError('Quantity must be greater than zero.')

    @api.constrains('frequency_days')
    def _check_frequency_days(self):
        for record in self:
            if record.frequency_days is not None and record.frequency_days <= 0:
                raise ValidationError('Frequency must be greater than zero days.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_lubrification_point') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'inactive'})

    def action_reset(self):
        self.write({'state': 'draft'})

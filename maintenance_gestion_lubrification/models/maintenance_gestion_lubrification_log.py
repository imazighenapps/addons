# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionLubrificationLog(models.Model):
    _name = 'maintenance_gestion_lubrification_log'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Lubrication Log'
    _order = 'date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    point_id = fields.Many2one('maintenance_gestion_lubrification_point', string="Lubrication Point", required=True, index=True, ondelete='restrict')
    date = fields.Date(string="Date", required=True, default=fields.Date.context_today)
    quantity_ml = fields.Float(string="Quantity Applied (ml)", required=True, digits=(16, 1))
    technician_id = fields.Many2one('res.users', string="Technician", default=lambda self: self.env.user, ondelete='set null')
    observation = fields.Text(string="Observation")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('quantity_ml')
    def _check_quantity_ml(self):
        for record in self:
            if record.quantity_ml is not None and record.quantity_ml <= 0:
                raise ValidationError('Applied quantity must be greater than zero.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_lubrification_log') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'done'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_reset(self):
        self.write({'state': 'draft'})

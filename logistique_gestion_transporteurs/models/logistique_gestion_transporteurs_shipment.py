# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionTransporteursShipment(models.Model):
    _name = 'logistique_gestion_transporteurs_shipment'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Carrier Shipment'
    _order = 'shipment_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('in_transit', 'In Transit'), ('delivered', 'Delivered'), ('incident', 'Incident'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    carrier_id = fields.Many2one('logistique_gestion_transporteurs_carrier', string="Carrier", required=True, index=True, ondelete='restrict')
    shipment_date = fields.Date(string="Shipment Date", required=True, default=fields.Date.context_today)
    origin = fields.Char(string="Origin", required=True)
    destination = fields.Char(string="Destination", required=True)
    planned_delivery_date = fields.Date(string="Planned Delivery Date", required=True)
    actual_delivery_date = fields.Date(string="Actual Delivery Date")
    on_time = fields.Boolean(string="On Time", compute='_compute_on_time', store=True)
    cost = fields.Float(string="Cost", digits=(16, 2))
    incident_note = fields.Text(string="Incident Note")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('planned_delivery_date', 'actual_delivery_date')
    def _compute_on_time(self):
        for record in self:
            record.on_time = bool(record.actual_delivery_date and record.planned_delivery_date and record.actual_delivery_date <= record.planned_delivery_date)

    @api.constrains('cost')
    def _check_cost(self):
        for record in self:
            if (record.cost or 0.0) < 0:
                raise ValidationError('Cost cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_transporteurs_shipment') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'in_transit'})

    def action_done(self):
        self.write({'state': 'delivered'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

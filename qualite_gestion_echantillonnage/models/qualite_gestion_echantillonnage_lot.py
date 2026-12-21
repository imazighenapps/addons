# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionEchantillonnageLot(models.Model):
    _name = 'qualite_gestion_echantillonnage_lot'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Received Lot'
    _order = 'receipt_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'In Inspection'), ('done', 'Released'), ('cancelled', 'Rejected')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    product_reference = fields.Char(string="Item Reference", required=True, index=True, size=64)
    supplier_id = fields.Many2one('res.partner', string="Supplier", ondelete='restrict')
    receipt_date = fields.Date(string="Receipt Date", required=True, default=fields.Date.context_today)
    lot_quantity = fields.Integer(string="Lot Quantity", required=True, default=0)
    plan_id = fields.Many2one('qualite_gestion_echantillonnage_plan', string="Sampling Plan", ondelete='restrict')
    sample_size = fields.Integer(string="Planned Sample Size", required=True, default=0)
    inspection_severity = fields.Selection([('normal', 'Normal'), ('tightened', 'Tightened'), ('reduced', 'Reduced')], string="Inspection Severity", required=True, default='normal')
    defectives_found = fields.Integer(string="Defectives Found", default=0)
    decision = fields.Selection([('accept', 'Accept'), ('reject', 'Reject'), ('rework', 'Rework'), ('sort', 'Sort and Re-Inspect'), ('return_to_supplier', 'Return to Supplier')], string="Lot Decision", tracking=True, default='accept')
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Quality Inspector", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('lot_quantity')
    def _check_lot_quantity(self):
        for record in self:
            if record.lot_quantity < 1:
                raise ValidationError('The received lot quantity must be at least one unit.')

    @api.constrains('defectives_found')
    def _check_defectives_found(self):
        for record in self:
            if record.defectives_found > record.sample_size:
                raise ValidationError('Defectives found cannot exceed the inspected sample size.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_echantillonnage_lot') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

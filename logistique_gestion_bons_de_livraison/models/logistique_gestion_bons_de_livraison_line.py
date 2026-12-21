# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionBonsDeLivraisonLine(models.Model):
    _name = 'logistique_gestion_bons_de_livraison_line'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Delivery Line'
    _order = 'sequence,  name'

    state = fields.Selection([('draft', 'Draft'), ('ok', 'OK'), ('missing', 'Missing'), ('damaged', 'Damaged')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Product / Description", required=True)
    delivery_id = fields.Many2one('logistique_gestion_bons_de_livraison_delivery', string="Delivery Note", required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(string="Sequence", default=10)
    quantity_expected = fields.Float(string="Quantity Expected", required=True, digits=(16, 2))
    quantity_received = fields.Float(string="Quantity Received", default=0.0, digits=(16, 2))
    gap_qty = fields.Float(string="Gap", compute='_compute_gap_qty', store=True, digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('quantity_expected', 'quantity_received')
    def _compute_gap_qty(self):
        for record in self:
            record.gap_qty = round((record.quantity_expected or 0.0) - (record.quantity_received or 0.0), 2)

    @api.constrains('quantity_expected')
    def _check_quantity_expected(self):
        for record in self:
            if record.quantity_expected is not None and record.quantity_expected <= 0:
                raise ValidationError('Expected quantity must be greater than zero.')

    @api.constrains('quantity_received')
    def _check_quantity_received(self):
        for record in self:
            if (record.quantity_received or 0.0) < 0:
                raise ValidationError('Received quantity cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_bons_de_livraison_line') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'ok'})

    def action_done(self):
        self.write({'state': 'damaged'})

    def action_reset(self):
        self.write({'state': 'draft'})

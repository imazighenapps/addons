# -*- coding: utf-8 -*-
"""Repair order line: parts (informational in V1) and labor (spec 5.6).
No stock consumption: product_id is an optional reference / suggested
price only, and module ``stock`` is intentionally not a dependency."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class MotorhomeRepairLine(models.Model):
    _name = 'motorhome.repair.line'
    _description = 'Motorhome Repair Line'
    _order = 'order_id, sequence, id'

    order_id = fields.Many2one(
        comodel_name='motorhome.repair.order', string='Repair Order',
        required=True, ondelete='cascade', check_company=True)
    sequence = fields.Integer(string='Sequence', required=True, default=10)
    line_type = fields.Selection(
        selection=[
            ('part', 'Part'),
            ('labor', 'Labor'),
        ], string='Type', required=True, default='part')
    product_id = fields.Many2one(
        comodel_name='product.product', string='Product',
        ondelete='restrict',
        help='Optional reference. For labor lines, a service product; '
             'for part lines, information only in V1 (no stock move).')
    description = fields.Char(string='Description', required=True)
    quantity = fields.Float(string='Quantity', required=True, default=1.0,
                            help='Hours for labor lines.')
    currency_id = fields.Many2one(
        comodel_name='res.currency', string='Currency',
        related='order_id.currency_id', readonly=True)
    price_unit = fields.Monetary(
        string='Unit Price', required=True, default=0.0,
        currency_field='currency_id')
    subtotal = fields.Monetary(
        string='Subtotal', required=True, default=0.0,
        compute='_compute_subtotal', store=True,
        currency_field='currency_id')

    @api.depends('quantity', 'price_unit')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.quantity * line.price_unit

    @api.constrains('quantity', 'price_unit')
    def _constrains_line_amounts(self):
        for line in self:
            if line.quantity <= 0:
                raise ValidationError(_(
                    'The quantity must be greater than 0.'))
            if line.price_unit < 0:
                raise ValidationError(_(
                    'The unit price cannot be negative.'))

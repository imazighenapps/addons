# -*- coding: utf-8 -*-
from odoo import fields, models


class SupplierAsnReceipt(models.Model):
    _name = "supplier.asn.receipt"
    _description = "Supplier ASN Receipt Link"
    _order = "receipt_date desc, id desc"

    asn_line_id = fields.Many2one("supplier.asn.line", required=True, ondelete="cascade", index=True)
    asn_id = fields.Many2one(related="asn_line_id.asn_id", store=True, readonly=True)
    picking_id = fields.Many2one("stock.picking", string="Receipt", readonly=True)
    move_line_id = fields.Many2one("stock.move.line", string="Move Line", readonly=True)
    received_qty = fields.Float(string="Received Qty", readonly=True)
    receipt_date = fields.Datetime(readonly=True)
    validated_by = fields.Many2one("res.users", readonly=True, default=lambda self: self.env.user)

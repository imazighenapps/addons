# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SupplierAsnLine(models.Model):
    _name = "supplier.asn.line"
    _description = "Supplier ASN Line"
    _order = "asn_id, id"

    asn_id = fields.Many2one("supplier.asn", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="asn_id.company_id", store=True, readonly=True)
    partner_id = fields.Many2one(related="asn_id.partner_id", store=True, readonly=True)
    purchase_id = fields.Many2one("purchase.order", string="Purchase Order")
    purchase_line_id = fields.Many2one("purchase.order.line", string="Purchase Line")
    product_id = fields.Many2one("product.product", required=True)
    product_uom_id = fields.Many2one("uom.uom", string="UoM")
    announced_qty = fields.Float(string="Announced Qty", required=True)
    received_qty = fields.Float(string="Received Qty", compute="_compute_received", store=True)
    variance_qty = fields.Float(string="Variance", compute="_compute_received", store=True)
    line_state = fields.Selection([
        ("pending", "Pending"),
        ("partial", "Partially Received"),
        ("received", "Received"),
        ("over", "Over Received"),
    ], compute="_compute_received", store=True)
    receipt_ids = fields.One2many("supplier.asn.receipt", "asn_line_id", string="Receipts")

    @api.depends("receipt_ids.received_qty", "announced_qty")
    def _compute_received(self):
        for rec in self:
            received = sum(rec.receipt_ids.mapped("received_qty"))
            rec.received_qty = received
            rec.variance_qty = received - rec.announced_qty
            if received <= 0:
                rec.line_state = "pending"
            elif received < rec.announced_qty:
                rec.line_state = "partial"
            elif received > rec.announced_qty:
                rec.line_state = "over"
            else:
                rec.line_state = "received"

    @api.constrains("announced_qty")
    def _check_qty(self):
        for rec in self:
            if rec.announced_qty < 0:
                raise ValidationError(_("Announced quantity cannot be negative."))

    def _reconcile_receipts(self):
        Receipt = self.env["supplier.asn.receipt"]
        for line in self:
            if not line.purchase_line_id:
                continue
            moves = self.env["stock.move"].search([
                ("purchase_line_id", "=", line.purchase_line_id.id),
                ("state", "=", "done"),
                ("picking_id.picking_type_code", "=", "incoming"),
            ])
            for move in moves:
                for ml in move.move_line_ids.filtered(lambda m: m.state == "done"):
                    existing = Receipt.search([("move_line_id", "=", ml.id), ("asn_line_id", "=", line.id)], limit=1)
                    if existing:
                        existing.write({"received_qty": ml.quantity})
                    else:
                        Receipt.create({
                            "asn_line_id": line.id,
                            "picking_id": ml.picking_id.id,
                            "move_line_id": ml.id,
                            "received_qty": ml.quantity,
                            "receipt_date": ml.date or fields.Datetime.now(),
                        })

# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class EcoAffectedObject(models.Model):
    _name = "eco.affected.object"
    _description = "ECO Affected Object"
    _order = "eco_id, object_type, id"

    eco_id = fields.Many2one("eco.request", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="eco_id.company_id", store=True, readonly=True)
    object_type = fields.Selection([
        ("bom", "Bill of Materials"),
        ("product_tmpl", "Product"),
        ("product", "Product Variant"),
        ("mo", "Manufacturing Order"),
        ("po", "Purchase Order"),
        ("stock", "Stock / Inventory"),
        ("other", "Other"),
    ], required=True, default="bom", index=True)
    reference = fields.Reference(selection="_selection_reference", string="Affected Record")
    display_name_snapshot = fields.Char(string="Object Snapshot", required=True)
    relation_type = fields.Selection([
        ("direct", "Direct"), ("indirect", "Indirect"), ("impacted", "Impacted")
    ], default="direct", required=True)
    impact_status = fields.Selection([
        ("to_review", "To Review"), ("confirmed", "Confirmed"), ("not_impacted", "Not Impacted")
    ], default="to_review", required=True, index=True)
    confirmed_by = fields.Many2one("res.users", readonly=True)
    confirmed_at = fields.Datetime(readonly=True)
    note = fields.Text()

    @api.model
    def _selection_reference(self):
        return [
            ("mrp.bom", "Bill of Materials"),
            ("product.template", "Product"),
            ("product.product", "Product Variant"),
            ("mrp.production", "Manufacturing Order"),
            ("purchase.order", "Purchase Order"),
            ("stock.quant", "Stock Quant"),
        ]

    @api.onchange("reference")
    def _onchange_reference(self):
        for rec in self:
            if rec.reference and not rec.display_name_snapshot:
                rec.display_name_snapshot = rec.reference.display_name
            if rec.reference and rec.reference._name == 'mrp.bom':
                rec.object_type = 'bom'
            elif rec.reference and rec.reference._name == 'product.template':
                rec.object_type = 'product_tmpl'
            elif rec.reference and rec.reference._name == 'product.product':
                rec.object_type = 'product'
            elif rec.reference and rec.reference._name == 'mrp.production':
                rec.object_type = 'mo'
            elif rec.reference and rec.reference._name == 'purchase.order':
                rec.object_type = 'po'
            elif rec.reference and rec.reference._name == 'stock.quant':
                rec.object_type = 'stock'

    def action_confirm(self):
        for rec in self:
            rec.write({
                'impact_status': 'confirmed',
                'confirmed_by': self.env.user.id,
                'confirmed_at': fields.Datetime.now(),
            })

    def action_not_impacted(self):
        for rec in self:
            rec.write({
                'impact_status': 'not_impacted',
                'confirmed_by': self.env.user.id,
                'confirmed_at': fields.Datetime.now(),
            })

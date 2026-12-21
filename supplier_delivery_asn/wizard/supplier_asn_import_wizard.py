# -*- coding: utf-8 -*-
import base64
import csv
import io
from odoo import _, fields, models
from odoo.exceptions import ValidationError


class SupplierAsnImportWizard(models.TransientModel):
    _name = 'supplier.asn.import.wizard'
    _description = 'Import Supplier ASN CSV'

    filename = fields.Char()
    file_data = fields.Binary(string='CSV File', required=True)
    delimiter = fields.Selection([(',', 'Comma'), (';', 'Semicolon'), ('\t', 'Tab')], default=',', required=True)
    preview_line_ids = fields.One2many('supplier.asn.import.line', 'wizard_id', string='Preview')
    error_count = fields.Integer(compute='_compute_counts')
    valid_count = fields.Integer(compute='_compute_counts')
    state = fields.Selection([('draft','Draft'),('preview','Preview')], default='draft')

    def _compute_counts(self):
        for rec in self:
            rec.error_count = len(rec.preview_line_ids.filtered('error_message'))
            rec.valid_count = len(rec.preview_line_ids.filtered(lambda l: not l.error_message))

    def action_preview(self):
        self.ensure_one()
        self.preview_line_ids.unlink()
        try:
            content = base64.b64decode(self.file_data).decode('utf-8-sig')
        except Exception:
            content = base64.b64decode(self.file_data).decode('latin-1')
        reader = csv.DictReader(io.StringIO(content), delimiter=self.delimiter)
        lines = []
        for i, row in enumerate(reader, start=2):
            row = { (k or '').strip().lower(): (v or '').strip() for k,v in row.items() }
            partner = self.env['res.partner'].search([('name','=',row.get('supplier',''))], limit=1)
            product = self.env['product.product'].search(['|',('default_code','=',row.get('product_code','')),('name','=',row.get('product',''))], limit=1)
            po = self.env['purchase.order'].search([('name','=',row.get('purchase_order',''))], limit=1) if row.get('purchase_order') else False
            errors = []
            if not row.get('supplier'): errors.append('Missing supplier')
            elif not partner: errors.append(f"Supplier not found: {row.get('supplier')}")
            if not row.get('product') and not row.get('product_code'): errors.append('Missing product')
            elif not product: errors.append(f"Product not found: {row.get('product_code') or row.get('product')}")
            qty = 0.0
            try:
                qty = float(row.get('announced_qty','0').replace(',','.'))
            except Exception:
                errors.append('Invalid announced_qty')
            if qty <= 0: errors.append('announced_qty must be > 0')
            eta = row.get('eta') or False
            lines.append((0,0,{
                'row_number': i,
                'supplier_name': row.get('supplier',''),
                'product_name': row.get('product_code') or row.get('product',''),
                'purchase_name': row.get('purchase_order',''),
                'eta': eta or False,
                'announced_qty': qty,
                'error_message': '; '.join(errors),
                'partner_id': partner.id if partner else False,
                'product_id': product.id if product else False,
                'purchase_id': po.id if po else False,
                'supplier_reference': row.get('supplier_reference',''),
                'carrier': row.get('carrier',''),
                'tracking_reference': row.get('tracking',''),
            }))
        self.write({'preview_line_ids': lines, 'state': 'preview'})
        return {'type': 'ir.actions.act_window','res_model': self._name,'res_id': self.id,'view_mode': 'form','target': 'new'}

    def action_import(self):
        self.ensure_one()
        valid = self.preview_line_ids.filtered(lambda l: not l.error_message)
        if not valid:
            raise ValidationError(_('No valid lines to import.'))
        groups = {}
        for l in valid:
            key = (l.partner_id.id, l.supplier_reference or '', l.eta or False, l.purchase_id.id or False)
            groups.setdefault(key, []).append(l)
        created = self.env['supplier.asn']
        for (partner_id, ref, eta, po_id), items in groups.items():
            vals = {
                'partner_id': partner_id,
                'supplier_reference': ref or False,
                'eta': eta or False,
                'purchase_ids': [(6,0,[po_id])] if po_id else False,
                'line_ids': [(0,0,{
                    'product_id': it.product_id.id,
                    'announced_qty': it.announced_qty,
                    'purchase_id': it.purchase_id.id or False,
                    'product_uom_id': it.product_id.uom_po_id.id or it.product_id.uom_id.id,
                }) for it in items],
            }
            created |= self.env['supplier.asn'].create(vals)
        action = self.env.ref('supplier_delivery_asn.action_supplier_asn').read()[0]
        action['domain'] = [('id','in',created.ids)]
        return action


class SupplierAsnImportLine(models.TransientModel):
    _name = 'supplier.asn.import.line'
    _description = 'Import Supplier ASN Preview Line'

    wizard_id = fields.Many2one('supplier.asn.import.wizard', required=True, ondelete='cascade')
    row_number = fields.Integer()
    supplier_name = fields.Char()
    product_name = fields.Char()
    purchase_name = fields.Char()
    eta = fields.Char()
    announced_qty = fields.Float()
    error_message = fields.Char()
    partner_id = fields.Many2one('res.partner')
    product_id = fields.Many2one('product.product')
    purchase_id = fields.Many2one('purchase.order')
    supplier_reference = fields.Char()
    carrier = fields.Char()
    tracking_reference = fields.Char()

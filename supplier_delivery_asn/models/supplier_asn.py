# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SupplierAsn(models.Model):
    _name = "supplier.asn"
    _description = "Supplier Advance Shipping Notice"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "eta desc, id desc"

    name = fields.Char(default="New", copy=False, required=True, tracking=True)
    supplier_reference = fields.Char(string="Supplier Reference", tracking=True)
    partner_id = fields.Many2one("res.partner", string="Supplier", required=True, tracking=True, domain="[('supplier_rank','>',0)]")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, index=True)
    warehouse_id = fields.Many2one("stock.warehouse", tracking=True)
    purchase_ids = fields.Many2many("purchase.order", string="Purchase Orders", domain="[('partner_id','=',partner_id), ('company_id','=',company_id)]")
    shipment_date = fields.Date(tracking=True)
    eta = fields.Date(string="ETA", tracking=True)
    carrier = fields.Char()
    tracking_reference = fields.Char()
    state = fields.Selection([
        ("draft", "Draft"),
        ("confirmed", "Confirmed"),
        ("in_transit", "In Transit"),
        ("received", "Received"),
        ("closed", "Closed"),
        ("cancelled", "Cancelled"),
    ], default="draft", required=True, tracking=True, index=True)
    line_ids = fields.One2many("supplier.asn.line", "asn_id", string="Lines", copy=True)
    issue_ids = fields.One2many("supplier.delivery.issue", "asn_id", string="Issues")
    issue_count = fields.Integer(compute="_compute_counts")
    receipt_count = fields.Integer(compute="_compute_counts")
    note = fields.Text()

    # OTIF / tolerances
    date_reference = fields.Selection([
        ('eta', 'ETA'),
        ('shipment_date', 'Shipment Date'),
        ('commitment', 'Purchase Commitment Date'),
    ], default='eta', required=True, tracking=True)
    on_time_tolerance_days = fields.Integer(string="On-time Tolerance (days)", default=0)
    qty_tolerance_pct = fields.Float(string="Qty Tolerance (%)", default=0.0)
    actual_receipt_date = fields.Datetime(compute="_compute_kpis", store=True)
    delay_days = fields.Float(compute="_compute_kpis", store=True)
    on_time = fields.Boolean(compute="_compute_kpis", store=True)
    completeness_pct = fields.Float(compute="_compute_kpis", store=True)
    in_full = fields.Boolean(compute="_compute_kpis", store=True)
    otif = fields.Boolean(string="OTIF", compute="_compute_kpis", store=True)
    kpi_note = fields.Char(compute="_compute_kpis", store=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("supplier.asn") or "New"
        return super().create(vals_list)

    @api.depends("issue_ids", "line_ids.receipt_ids")
    def _compute_counts(self):
        for rec in self:
            rec.issue_count = len(rec.issue_ids)
            rec.receipt_count = len(rec.line_ids.mapped("receipt_ids"))

    @api.depends('line_ids.announced_qty', 'line_ids.received_qty', 'line_ids.receipt_ids.receipt_date',
                 'eta', 'shipment_date', 'date_reference', 'on_time_tolerance_days', 'qty_tolerance_pct', 'purchase_ids.date_planned')
    def _compute_kpis(self):
        for rec in self:
            receipts = rec.line_ids.mapped('receipt_ids')
            actual = min(receipts.mapped('receipt_date')) if receipts else False
            rec.actual_receipt_date = actual
            # reference date
            ref = False
            if rec.date_reference == 'eta':
                ref = rec.eta
            elif rec.date_reference == 'shipment_date':
                ref = rec.shipment_date
            elif rec.date_reference == 'commitment':
                dates = [d.date() if hasattr(d, 'date') else d for d in rec.purchase_ids.mapped('date_planned') if d]
                ref = min(dates) if dates else rec.eta
            delay = 0.0
            on_time = False
            if actual and ref:
                actual_d = actual.date() if hasattr(actual, 'date') else actual
                delay = (actual_d - ref).days
                on_time = delay <= (rec.on_time_tolerance_days or 0)
            elif not actual:
                on_time = False
            rec.delay_days = delay
            rec.on_time = on_time
            announced = sum(rec.line_ids.mapped('announced_qty'))
            received = sum(rec.line_ids.mapped('received_qty'))
            completeness = (received / announced * 100.0) if announced else 0.0
            rec.completeness_pct = completeness
            tol = rec.qty_tolerance_pct or 0.0
            rec.in_full = announced > 0 and received >= announced * (1.0 - tol / 100.0)
            rec.otif = rec.on_time and rec.in_full
            rec.kpi_note = _("On-time: %s, Completeness: %.1f%%, OTIF: %s") % (
                _('Yes') if rec.on_time else _('No'), completeness, _('Yes') if rec.otif else _('No'))

    def action_confirm(self):
        for rec in self:
            if not rec.line_ids:
                raise ValidationError(_("Add at least one ASN line before confirming %s.") % rec.name)
            rec.state = "confirmed"

    def action_in_transit(self):
        self.filtered(lambda r: r.state == "confirmed").write({"state": "in_transit"})

    def action_reconcile(self):
        for rec in self:
            rec.line_ids._reconcile_receipts()
            rec._compute_kpis()
            # auto issues
            rec._generate_delivery_issues()
            all_received = rec.line_ids and all(l.received_qty >= l.announced_qty and l.announced_qty > 0 for l in rec.line_ids)
            if all_received:
                rec.state = "received"
            elif any(l.received_qty > 0 for l in rec.line_ids):
                rec.state = "in_transit"
        return True

    def _generate_delivery_issues(self):
        Issue = self.env['supplier.delivery.issue']
        for rec in self:
            existing_types = set(rec.issue_ids.filtered(lambda i: i.state != 'cancelled').mapped('issue_type'))
            if rec.actual_receipt_date and rec.eta:
                actual_d = rec.actual_receipt_date.date()
                if actual_d > rec.eta and (actual_d - rec.eta).days > (rec.on_time_tolerance_days or 0) and 'late' not in existing_types:
                    Issue.create({'name': f'Late delivery - {rec.name}', 'asn_id': rec.id, 'issue_type': 'late', 'severity': 'medium'})
                if actual_d < rec.eta and 'early' not in existing_types:
                    Issue.create({'name': f'Early delivery - {rec.name}', 'asn_id': rec.id, 'issue_type': 'early', 'severity': 'low'})
            for line in rec.line_ids:
                if line.received_qty and line.received_qty < line.announced_qty and 'shortage' not in existing_types:
                    Issue.create({'name': f'Shortage - {line.product_id.display_name}', 'asn_id': rec.id, 'asn_line_id': line.id, 'issue_type': 'shortage', 'severity': 'high'})
                    existing_types.add('shortage')
                if line.received_qty > line.announced_qty and 'overage' not in existing_types:
                    Issue.create({'name': f'Overage - {line.product_id.display_name}', 'asn_id': rec.id, 'asn_line_id': line.id, 'issue_type': 'overage', 'severity': 'low'})
                    existing_types.add('overage')
            if not rec.supplier_reference and 'reference' not in existing_types:
                Issue.create({'name': f'Missing supplier reference - {rec.name}', 'asn_id': rec.id, 'issue_type': 'reference', 'severity': 'low'})

    def action_close(self):
        self._compute_kpis()
        self.write({"state": "closed"})

    def action_cancel(self):
        self.write({"state": "cancelled"})

    def action_open_scorecard(self):
        self.ensure_one()
        action = self.env.ref('supplier_delivery_asn.action_supplier_delivery_scorecard').read()[0]
        action['domain'] = [('partner_id', '=', self.partner_id.id), ('company_id', '=', self.company_id.id)]
        action['context'] = {'default_partner_id': self.partner_id.id, 'default_company_id': self.company_id.id}
        return action

    def action_push_vendor_score(self):
        """Optional bridge: create/update vendor.review if vendor_score module is installed."""
        for rec in self:
            if 'vendor.review' not in self.env:
                raise ValidationError(_("VendorScore module is not installed. Install vendor_score to use this bridge."))
            period_end = (rec.actual_receipt_date.date() if rec.actual_receipt_date else rec.eta or fields.Date.context_today(rec))
            period_start = period_end.replace(day=1)
            review = self.env['vendor.review'].search([
                ('partner_id', '=', rec.partner_id.id),
                ('company_id', '=', rec.company_id.id),
                ('period_start', '=', period_start),
                ('period_end', '=', period_end),
            ], limit=1)
            vals = {
                'partner_id': rec.partner_id.id,
                'company_id': rec.company_id.id,
                'period_start': period_start,
                'period_end': period_end,
                'on_time_rate': 100.0 if rec.on_time else 0.0,
                'fill_rate': rec.completeness_pct,
                'quality_rate': 100.0,
                'price_variance': 0.0,
            }
            if review:
                review.write(vals)
            else:
                review = self.env['vendor.review'].create(vals)
            review.action_compute()
            rec.message_post(body=_("VendorScore review updated: %s (score %.1f).") % (review.name, review.score))
        return True

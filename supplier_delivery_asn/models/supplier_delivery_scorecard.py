# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class SupplierDeliveryScorecard(models.Model):
    _name = 'supplier.delivery.scorecard'
    _description = 'Supplier Delivery Scorecard'
    _order = 'period_end desc, partner_id'

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    partner_id = fields.Many2one('res.partner', string='Supplier', required=True, index=True)
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    asn_count = fields.Integer(string='ASN Count')
    receipt_count = fields.Integer(string='Receipt Lines')
    on_time_rate = fields.Float(string='On-Time Rate (%)')
    completeness_rate = fields.Float(string='Completeness (%)')
    otif_rate = fields.Float(string='OTIF (%)')
    avg_delay_days = fields.Float(string='Avg Delay (days)')
    issue_count = fields.Integer(string='Issues')
    sample_size = fields.Integer(string='Sample Size', help='Number of ASNs included in this scorecard period.')

    _sql_constraints = [
        ('uniq_scorecard_period', 'UNIQUE(company_id, partner_id, period_start, period_end)', 'Scorecard already exists for this supplier and period.'),
    ]

    @api.depends('partner_id', 'period_start', 'period_end')
    def _compute_name(self):
        for rec in self:
            rec.name = f"{rec.partner_id.name or ''} [{rec.period_start or ''} - {rec.period_end or ''}]".strip()

    @api.model
    def compute_for_period(self, company, partner, start, end):
        domain = [
            ('company_id', '=', company.id),
            ('partner_id', '=', partner.id),
            ('state', 'in', ['received', 'closed']),
            ('eta', '>=', start),
            ('eta', '<=', end),
        ]
        asns = self.env['supplier.asn'].search(domain)
        count = len(asns)
        vals = {
            'company_id': company.id,
            'partner_id': partner.id,
            'period_start': start,
            'period_end': end,
            'asn_count': count,
            'receipt_count': sum(asns.mapped('receipt_count')),
            'on_time_rate': (len(asns.filtered('on_time')) / count * 100.0) if count else 0.0,
            'completeness_rate': (sum(asns.mapped('completeness_pct')) / count) if count else 0.0,
            'otif_rate': (len(asns.filtered('otif')) / count * 100.0) if count else 0.0,
            'avg_delay_days': (sum(asns.mapped('delay_days')) / count) if count else 0.0,
            'issue_count': sum(asns.mapped('issue_count')),
            'sample_size': count,
        }
        existing = self.search([('company_id','=',company.id),('partner_id','=',partner.id),('period_start','=',start),('period_end','=',end)], limit=1)
        if existing:
            existing.write(vals)
            return existing
        return self.create(vals)

    def action_refresh(self):
        for rec in self:
            self.compute_for_period(rec.company_id, rec.partner_id, rec.period_start, rec.period_end)
        return True

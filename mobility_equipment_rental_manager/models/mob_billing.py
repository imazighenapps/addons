# -*- coding: utf-8 -*-
import calendar
import logging
from datetime import date, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .mob_equipment import EQUIPMENT_CATEGORIES

_logger = logging.getLogger(__name__)


def _period_bounds(period):
    """(period_start, period_end) dates for a 'YYYY-MM' period string."""
    try:
        year_s, month_s = period.split('-')
        year, month = int(year_s), int(month_s)
        start = date(year, month, 1)
        end = date(year, month, calendar.monthrange(year, month)[1])
    except (ValueError, AttributeError):
        raise ValidationError(_(
            'Invalid billing period %s: expected YYYY-MM.', period or ''))
    return start, end


class MobBillingPeriod(models.Model):
    _name = 'mob.billing.period'
    _description = 'Mobility Rental Billing Period'
    _inherit = ['mail.thread']
    _order = 'period desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    partner_id = fields.Many2one(
        'res.partner', required=True, ondelete='restrict', index=True)
    period = fields.Char(required=True, index=True,
                         help='Billing period, format YYYY-MM.')
    period_start = fields.Date(compute='_compute_period_dates', store=True)
    period_end = fields.Date(compute='_compute_period_dates', store=True)
    state = fields.Selection([
        ('pending', 'Pending'),
        ('generated', 'Generated'),
    ], required=True, default='pending', index=True)
    invoice_id = fields.Many2one(
        'account.move', ondelete='restrict', readonly=True)
    line_ids = fields.One2many('mob.billing.line', 'billing_period_id')
    line_count = fields.Integer(compute='_compute_line_count', store=True)
    total_amount = fields.Monetary(
        compute='_compute_total_amount', store=True,
        currency_field='currency_id')
    generated_at = fields.Datetime(readonly=True)
    generated_by_id = fields.Many2one('res.users', readonly=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        ondelete='restrict', index=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', store=True)

    _sql_constraints = [
        ('mob_billing_period_partner_period_unique',
         'UNIQUE(partner_id, period, company_id)',
         'A billing period already exists for this partner, period '
         'and company.'),
    ]

    @api.depends('partner_id.name', 'period')
    def _compute_name(self):
        for rec in self:
            rec.name = '%s — %s' % (rec.partner_id.name or '', rec.period)

    @api.depends('period')
    def _compute_period_dates(self):
        for rec in self:
            if rec.period:
                rec.period_start, rec.period_end = _period_bounds(
                    rec.period)
            else:
                rec.period_start = rec.period_end = False

    @api.depends('line_ids')
    def _compute_line_count(self):
        for rec in self:
            rec.line_count = len(rec.line_ids)

    @api.depends('line_ids.amount')
    def _compute_total_amount(self):
        for rec in self:
            total = sum(rec.line_ids.mapped('amount'))
            currency = rec.currency_id or rec.company_id.currency_id
            rec.total_amount = currency.round(total) if currency else total

    @api.constrains('partner_id', 'period', 'company_id')
    def _check_period_unique(self):
        """Python mirror of UNIQUE(partner_id, period, company_id):
        _sql_constraints is ignored in Odoo 19/20."""
        for rec in self:
            duplicates = self.search([
                ('partner_id', '=', rec.partner_id.id),
                ('period', '=', rec.period),
                ('company_id', '=', rec.company_id.id),
                ('id', '!=', rec.id),
            ])
            if duplicates:
                raise ValidationError(_(
                    'A billing period already exists for partner %s in '
                    '%s.', rec.partner_id.name, rec.period))

    # ------------------------------------------------------------- helpers
    @api.model
    def ensure_period(self, partner, period, company):
        """Get-or-create the unique period record for partner/period/company."""
        try:
            partner_rec = partner.ensure_one()
        except AttributeError:
            partner_rec = self.env['res.partner'].browse(partner)
        try:
            company_rec = company.ensure_one()
        except AttributeError:
            company_rec = self.env['res.company'].browse(company)
        existing = self.search([
            ('partner_id', '=', partner_rec.id),
            ('period', '=', period),
            ('company_id', '=', company_rec.id),
        ], limit=1)
        if existing:
            return existing
        return self.create({
            'partner_id': partner_rec.id,
            'period': period,
            'company_id': company_rec.id,
        })

    @api.model
    def _get_billable_lines(self, partner, period, company):
        """Contract lines billable for partner on period (spec 6.1),
        sorted by serial number. Full month, no pro-rating (E5)."""
        period_start, period_end = _period_bounds(period)
        lines = self.env['mob.contract.line'].search([
            ('contract_id.partner_id', '=', partner.id),
            ('company_id', '=', company.id),
        ])
        billable = []
        for line in lines:
            contract = line.contract_id
            if contract.state not in ('active', 'ended'):
                continue
            if contract.start_date > period_end:
                continue
            if contract.end_date and contract.end_date < period_start:
                continue
            delivered, returned = line._get_rental_dates()
            if not delivered or delivered > period_end:
                continue
            if returned and returned < period_start:
                continue
            billable.append(line)
        billable.sort(key=lambda l: l.equipment_id.serial_number or '')
        return billable

    # ---------------------------------------------------------- generation
    def action_generate_invoice(self):
        """Generate the draft invoice for this period (spec 6.4).
        Returns the account.move draft. Idempotent."""
        self.ensure_one()
        period_rec = self
        partner = period_rec.partner_id
        company = period_rec.company_id
        period = period_rec.period
        ref = 'MOB-%s-%s' % (partner.id, period)

        # 1. Idempotence first.
        if period_rec.invoice_id:
            return period_rec.invoice_id
        existing_move = self.env['account.move'].search([
            ('move_type', '=', 'out_invoice'),
            ('company_id', '=', company.id),
            ('ref', '=', ref),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if existing_move:
            period_rec.write({
                'invoice_id': existing_move.id,
                'state': 'generated',
                'generated_at': period_rec.generated_at
                or fields.Datetime.now(),
                'generated_by_id': period_rec.generated_by_id.id
                or self.env.user.id,
            })
            return existing_move

        # 2. Candidates (before any write).
        billable = self._get_billable_lines(partner, period, company)
        if not billable:
            raise ValidationError(_(
                'No equipment rented by %s in %s.',
                partner.name, period))

        # 3. Sale journal, before any write.
        journal = self.env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', company.id),
        ], order='id', limit=1)
        if not journal:
            raise ValidationError(_(
                'No sale journal found for company %s: create one in '
                'Accounting before generating invoices.',
                company.name))

        # 4. Frozen snapshots (reused on retry after a failure).
        if not period_rec.line_ids:
            period_rec.write({
                'line_ids': [fields.Command.create({
                    'contract_id': line.contract_id.id,
                    'contract_line_id': line.id,
                    'equipment_id': line.equipment_id.id,
                    'equipment_serial_snapshot':
                        line.equipment_id.serial_number,
                    'equipment_category_snapshot':
                        line.equipment_id.category,
                    'monthly_price': line.monthly_price,
                    'quantity': 1.0,
                }) for line in billable],
            })
        snapshots = period_rec.line_ids.sorted(
            key=lambda l: l.equipment_serial_snapshot or '')

        # 5. Draft invoice.
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'company_id': company.id,
            'journal_id': journal.id,
            'invoice_date': period_rec.period_end,
            'ref': ref,
            'invoice_origin': _('Mobility Rental %s') % period,
            'line_ids': [fields.Command.create({
                'product_id': snap.contract_id.product_id.id,
                'name': snap.description,
                'quantity': 1.0,
                'price_unit': snap.monthly_price,
            }) for snap in snapshots],
        })

        # 6. Close the period.
        period_rec.write({
            'state': 'generated',
            'invoice_id': move.id,
            'generated_at': fields.Datetime.now(),
            'generated_by_id': self.env.user.id,
        })
        period_rec.message_post(body=_(
            'Invoice draft %s generated — %s') % (
                ref, period_rec.total_amount))
        return move

    def action_open_invoice(self):
        """Smart button target from the billing period form."""
        self.ensure_one()
        if not self.invoice_id:
            raise ValidationError(_(
                'No invoice has been generated for this period yet.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Invoice'),
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.invoice_id.id,
            'target': 'current',
        }

    # ----------------------------------------------------------- cron C1
    @api.model
    def cron_generate_previous_period(self, period=None):
        if not period:
            today = fields.Date.today()
            first_of_month = today.replace(day=1)
            period = (first_of_month - timedelta(days=1)).strftime('%Y-%m')
        lines = self.env['mob.contract.line'].search([
            ('contract_id.state', 'in', ('active', 'ended')),
        ])
        groups = {}
        for line in lines:
            key = (line.contract_id.partner_id.id,
                   line.company_id.id)
            groups.setdefault(key, line)
        for (partner_id, company_id), _line in groups.items():
            partner = self.env['res.partner'].browse(partner_id)
            company = self.env['res.company'].browse(company_id)
            if not partner.exists() or not company.exists():
                continue
            if not self._get_billable_lines(partner, period, company):
                continue
            try:
                period_rec = self.ensure_period(partner, period, company)
                period_rec.action_generate_invoice()
            except ValidationError as exc:
                _logger.error(
                    'Mobility billing generation failed for '
                    'partner_id=%s period=%s (%s)',
                    partner_id, period, type(exc).__name__)
        return True


class MobBillingLine(models.Model):
    _name = 'mob.billing.line'
    _description = 'Mobility Rental Billing Line'
    _order = 'id'

    billing_period_id = fields.Many2one(
        'mob.billing.period', required=True, ondelete='cascade',
        index=True)
    contract_id = fields.Many2one(
        'mob.contract', required=True, ondelete='restrict', index=True)
    contract_line_id = fields.Many2one(
        'mob.contract.line', required=True, ondelete='restrict',
        index=True)
    equipment_id = fields.Many2one(
        'mob.equipment', required=True, ondelete='restrict', index=True)
    equipment_serial_snapshot = fields.Char(required=True)
    equipment_category_snapshot = fields.Selection(
        EQUIPMENT_CATEGORIES, required=True)
    monthly_price = fields.Monetary(required=True,
                                    currency_field='currency_id')
    quantity = fields.Float(required=True, default=1.0)
    amount = fields.Monetary(
        compute='_compute_amount', store=True,
        currency_field='currency_id')
    description = fields.Char(compute='_compute_description', store=True)
    company_id = fields.Many2one(
        'res.company', related='billing_period_id.company_id',
        store=True, index=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', store=True)

    _sql_constraints = [
        ('mob_billing_line_unique',
         'UNIQUE(billing_period_id, contract_line_id)',
         'This contract line is already on the billing period.'),
        ('mob_billing_line_price_positive',
         'CHECK(monthly_price >= 0)',
         'The monthly price cannot be negative.'),
        ('mob_billing_line_quantity_one',
         'CHECK(quantity = 1)',
         'Billing quantity is always 1 in V1 (no pro-rating).'),
    ]

    @api.depends('quantity', 'monthly_price')
    def _compute_amount(self):
        for rec in self:
            amount = rec.quantity * rec.monthly_price
            currency = rec.currency_id or rec.company_id.currency_id
            rec.amount = currency.round(amount) if currency else amount

    @api.depends('equipment_serial_snapshot',
                 'equipment_category_snapshot', 'contract_id.name',
                 'billing_period_id.period')
    def _compute_description(self):
        labels = dict(EQUIPMENT_CATEGORIES)
        for rec in self:
            category_label = labels.get(
                rec.equipment_category_snapshot,
                rec.equipment_category_snapshot or '')
            rec.description = '%s (%s) — Location %s (%s)' % (
                rec.equipment_serial_snapshot or '',
                category_label,
                rec.billing_period_id.period or '',
                rec.contract_id.name or '')

    @api.constrains('billing_period_id', 'contract_line_id')
    def _check_unique_line(self):
        """Python mirror of UNIQUE(billing_period_id, contract_line_id):
        _sql_constraints is ignored in Odoo 19/20."""
        for rec in self:
            duplicates = self.search([
                ('billing_period_id', '=', rec.billing_period_id.id),
                ('contract_line_id', '=', rec.contract_line_id.id),
                ('id', '!=', rec.id),
            ])
            if duplicates:
                raise ValidationError(_(
                    'Contract line %s is already on billing period %s.',
                    rec.contract_line_id.equipment_id.serial_number,
                    rec.billing_period_id.period))

    @api.constrains('monthly_price', 'quantity')
    def _check_amounts(self):
        for rec in self:
            if rec.monthly_price < 0:
                raise ValidationError(_(
                    'The monthly price cannot be negative.'))
            if rec.quantity != 1.0:
                raise ValidationError(_(
                    'Billing quantity is always 1 in V1 (no pro-rating).'))

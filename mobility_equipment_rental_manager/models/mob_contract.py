# -*- coding: utf-8 -*-
from datetime import date, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .mob_equipment import EQUIPMENT_CATEGORIES, MANAGER_GROUP, _mob_notify


class MobContract(models.Model):
    _name = 'mob.contract'
    _description = 'Mobility Rental Contract'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(readonly=True)
    partner_id = fields.Many2one(
        'res.partner', string='Beneficiary', required=True,
        ondelete='restrict', index=True)
    user_id = fields.Many2one(
        'res.users', string='Contract Manager', required=True,
        default=lambda self: self.env.user)
    start_date = fields.Date(required=True, default=fields.Date.today)
    end_date = fields.Date()
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('ended', 'Ended'),
        ('cancelled', 'Cancelled'),
    ], required=True, default='draft', index=True)
    line_ids = fields.One2many('mob.contract.line', 'contract_id')
    equipment_count = fields.Integer(
        compute='_compute_equipment_count', store=True)
    monthly_total = fields.Monetary(
        compute='_compute_monthly_total', store=True,
        currency_field='currency_id')
    product_id = fields.Many2one(
        'product.product', string='Rental Product', required=True,
        domain="[('type', '=', 'service')]",
        default=lambda self: self.env.ref(
            'mobility_equipment_rental_manager.product_rental',
            raise_if_not_found=False))
    deposit_amount = fields.Monetary(
        default=0.0, currency_field='currency_id',
        help='Security deposit amount, for information only: no '
             'accounting entry is created by this module.')
    deposit_notes = fields.Char()
    delivery_ids = fields.One2many('mob.delivery', 'contract_id')
    return_ids = fields.One2many('mob.return', 'contract_id')
    billing_line_ids = fields.One2many('mob.billing.line', 'contract_id')
    expiry_alert_sent = fields.Boolean(default=False, readonly=True)
    days_to_expiry = fields.Integer(
        compute='_compute_days_to_expiry',
        search='_search_days_to_expiry')
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        ondelete='restrict', index=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', store=True)
    active = fields.Boolean(default=True)
    notes = fields.Text()

    _sql_constraints = [
        ('mob_contract_deposit_positive',
         'CHECK(deposit_amount >= 0)',
         'The deposit amount cannot be negative.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'mob.contract') or _('New')
        return super().create(vals_list)

    def write(self, vals):
        # A changed end date may fall back into the alert window:
        # re-arm the C4(b) alert (spec section 7).
        if 'end_date' in vals and 'expiry_alert_sent' not in vals:
            vals = dict(vals, expiry_alert_sent=False)
        return super().write(vals)

    @api.depends('line_ids')
    def _compute_equipment_count(self):
        for rec in self:
            rec.equipment_count = len(rec.line_ids)

    @api.depends('line_ids.monthly_price')
    def _compute_monthly_total(self):
        for rec in self:
            total = sum(rec.line_ids.mapped('monthly_price'))
            currency = rec.currency_id or rec.company_id.currency_id
            rec.monthly_total = currency.round(total) if currency else total

    @api.depends('state', 'end_date')
    def _compute_days_to_expiry(self):
        today = fields.Date.today()
        for rec in self:
            if rec.state == 'active' and rec.end_date:
                rec.days_to_expiry = (rec.end_date - today).days
            else:
                rec.days_to_expiry = 0

    @api.model
    def _search_days_to_expiry(self, operator, value):
        today = fields.Date.today()
        try:
            days = int(value)
        except (TypeError, ValueError):
            return [('id', '=', 0)]
        target = today + timedelta(days=days)
        base = [('state', '=', 'active'), ('end_date', '!=', False)]
        if operator in ('<=', '<'):
            return base + [('end_date', '>=', today),
                           ('end_date', '<', target + timedelta(days=1))]
        if operator in ('>=', '>'):
            return base + [('end_date', '>=', target)]
        if days == 0:
            equal_domain = ['|', ('state', '!=', 'active'),
                            '|', ('end_date', '=', False),
                            ('end_date', '=', today)]
        else:
            equal_domain = base + [('end_date', '=', target)]
        if operator == '=':
            return equal_domain
        if operator == '!=':
            return ['!'] + equal_domain
        return base

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for rec in self:
            if rec.end_date and rec.start_date and \
                    rec.end_date < rec.start_date:
                raise ValidationError(_(
                    'The end date cannot be before the start date.'))

    @api.constrains('deposit_amount')
    def _check_deposit(self):
        for rec in self:
            if rec.deposit_amount < 0:
                raise ValidationError(_(
                    'The deposit amount cannot be negative.'))

    # --------------------------------------------------------------- buttons
    def action_activate(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError(_(
                    'Only a draft contract can be activated.'))
            if not rec.line_ids:
                raise ValidationError(_(
                    'Contract %s has no equipment line: add at least one '
                    'equipment before activating.', rec.name))
            self_end = rec.end_date or date.max
            other_lines = self.env['mob.contract.line'].search([
                ('equipment_id', 'in', rec.line_ids.equipment_id.ids),
                ('contract_id.state', '=', 'active'),
                ('contract_id', '!=', rec.id),
            ])
            for line in other_lines:
                other = line.contract_id
                other_end = other.end_date or date.max
                if other.start_date <= self_end and \
                        rec.start_date <= other_end:
                    raise ValidationError(_(
                        'Equipment %s is already rented under active '
                        'contract %s on overlapping dates.',
                        line.equipment_id.serial_number, other.name))
            rec.write({
                'state': 'active',
                'expiry_alert_sent': False,
            })
            rec.message_post(body=_('Contract activated.'))
        return True

    def action_end(self):
        for rec in self:
            if rec.state != 'active':
                raise ValidationError(_(
                    'Only an active contract can be ended.'))
            rec.state = 'ended'
            rec.message_post(body=_('Contract ended.'))
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError(_(
                    'Only a draft contract can be cancelled; end an '
                    'active contract instead.'))
            rec.state = 'cancelled'
            rec.message_post(body=_('Contract cancelled.'))
        return True

    def action_back_to_draft(self):
        for rec in self:
            if not self.env.user.has_group(MANAGER_GROUP):
                raise ValidationError(_(
                    'Only a Mobility Rental Manager can reopen a '
                    'contract.'))
            if rec.state not in ('ended', 'cancelled'):
                raise ValidationError(_(
                    'Only an ended or cancelled contract can be '
                    'reopened as draft.'))
            rec.write({
                'state': 'draft',
                'expiry_alert_sent': False,
            })
            rec.message_post(body=_('Contract reopened as draft.'))
        return True

    # ----------------------------------------------------------- cron C4
    @api.model
    def cron_contract_end_and_alerts(self, today=None):
        today = today or fields.Date.today()
        # (a) End contracts past their end date.
        ended = self.search([
            ('state', '=', 'active'),
            ('end_date', '!=', False),
            ('end_date', '<', today.isoformat()),
        ])
        for rec in ended:
            rec.write({'state': 'ended'})
            rec.message_post(body=_(
                'Contract automatically ended: end date reached.'))
        # (b) Alert once per activation for contracts ending within 30 days.
        soon = self.search([
            ('state', '=', 'active'),
            ('end_date', '!=', False),
            ('end_date', '>=', today.isoformat()),
            ('end_date', '<=', (today + timedelta(days=30)).isoformat()),
            ('expiry_alert_sent', '=', False),
        ])
        for rec in soon:
            serials = ', '.join(
                sorted(rec.line_ids.equipment_id.mapped('serial_number')))
            subject = _('Rental contract ending soon %s — %s') % (
                rec.name, rec.partner_id.name or '')
            body = _(
                'Rental contract %s for %s ends on %s. Equipment: %s.'
            ) % (rec.name, rec.partner_id.name or '-',
                 rec.end_date.isoformat(), serials or '-')
            _mob_notify(self.env, rec,
                        rec.user_id.email if rec.user_id else False,
                        rec.company_id.email or False, subject, body)
            rec.write({'expiry_alert_sent': True})
        return True


class MobContractLine(models.Model):
    _name = 'mob.contract.line'
    _description = 'Mobility Rental Contract Line'
    _order = 'id'

    contract_id = fields.Many2one(
        'mob.contract', required=True, ondelete='cascade', index=True)
    equipment_id = fields.Many2one(
        'mob.equipment', required=True, ondelete='restrict', index=True)
    category = fields.Selection(
        EQUIPMENT_CATEGORIES, related='equipment_id.category', store=True)
    serial_number = fields.Char(
        related='equipment_id.serial_number', store=True)
    monthly_price = fields.Monetary(
        required=True, default=0.0, currency_field='currency_id')
    delivered_date = fields.Date(
        compute='_compute_delivered_date', store=True)
    returned_date = fields.Date(
        compute='_compute_returned_date', store=True)
    delivery_line_ids = fields.One2many(
        'mob.delivery.line', 'contract_line_id')
    return_line_ids = fields.One2many('mob.return.line', 'contract_line_id')
    billing_line_ids = fields.One2many(
        'mob.billing.line', 'contract_line_id')
    notes = fields.Text()
    company_id = fields.Many2one(
        'res.company', related='contract_id.company_id', store=True,
        index=True)
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', store=True)

    _sql_constraints = [
        ('mob_contract_line_equipement_unique',
         'UNIQUE(contract_id, equipment_id)',
         'This equipment is already on the contract.'),
        ('mob_contract_line_price_positive',
         'CHECK(monthly_price >= 0)',
         'The monthly price cannot be negative.'),
    ]

    @api.depends('delivery_line_ids.delivery_id.state',
                 'delivery_line_ids.delivery_id.actual_date')
    def _compute_delivered_date(self):
        for rec in self:
            dates = []
            for line in rec.delivery_line_ids:
                delivery = line.delivery_id
                if delivery.state == 'delivered' and delivery.actual_date:
                    dates.append(delivery.actual_date.date())
            rec.delivered_date = min(dates) if dates else False

    @api.depends('return_line_ids.return_id.state',
                 'return_line_ids.return_id.return_date')
    def _compute_returned_date(self):
        for rec in self:
            dates = []
            for line in rec.return_line_ids:
                ret = line.return_id
                if ret.state == 'confirmed' and ret.return_date:
                    dates.append(ret.return_date)
            rec.returned_date = min(dates) if dates else False

    @api.constrains('equipment_id', 'contract_id')
    def _check_equipement(self):
        """Python mirror of UNIQUE(contract_id, equipment_id) plus the
        multi-company coherence (SQL is ignored in Odoo 19/20)."""
        for rec in self:
            if rec.equipment_id.company_id != rec.contract_id.company_id:
                raise ValidationError(_(
                    'Equipment %s belongs to another company than '
                    'contract %s.',
                    rec.equipment_id.serial_number, rec.contract_id.name))
            duplicates = self.search([
                ('contract_id', '=', rec.contract_id.id),
                ('equipment_id', '=', rec.equipment_id.id),
                ('id', '!=', rec.id),
            ])
            if duplicates:
                raise ValidationError(_(
                    'Equipment %s is already on contract %s.',
                    rec.equipment_id.serial_number, rec.contract_id.name))

    @api.constrains('monthly_price')
    def _check_price(self):
        for rec in self:
            if rec.monthly_price < 0:
                raise ValidationError(_(
                    'The monthly price cannot be negative.'))

    def _get_rental_dates(self):
        """(delivered_date, returned_date) for billing eligibility.

        Linked document lines first (stored compute), then fallback by
        equipment + contract for delivery/return lines not linked to
        this contract line (spec section 6.1). Returns dates or False.
        """
        self.ensure_one()
        delivered = self.delivered_date or False
        if not delivered:
            lines = self.env['mob.delivery.line'].search([
                ('equipment_id', '=', self.equipment_id.id),
                ('delivery_id.state', '=', 'delivered'),
                '|',
                ('contract_line_id', '=', self.id),
                ('delivery_id.contract_id', '=', self.contract_id.id),
            ])
            dates = [l.delivery_id.actual_date.date()
                     for l in lines if l.delivery_id.actual_date]
            delivered = min(dates) if dates else False
        returned = self.returned_date or False
        if not returned:
            lines = self.env['mob.return.line'].search([
                ('equipment_id', '=', self.equipment_id.id),
                ('return_id.state', '=', 'confirmed'),
                '|',
                ('contract_line_id', '=', self.id),
                ('return_id.contract_id', '=', self.contract_id.id),
            ])
            dates = [l.return_id.return_date for l in lines
                     if l.return_id.return_date]
            returned = min(dates) if dates else False
        return delivered, returned

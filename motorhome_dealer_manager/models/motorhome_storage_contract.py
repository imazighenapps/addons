# -*- coding: utf-8 -*-
"""Storage (winterization / yard keeping) contract (spec 5.7, 7.5, 9.2).

V1 yard capacity is 1 unit per location and only an ``active`` contract
occupies the location. Occupancy is refused atomically before write
(see _check_location_free), with the stored @api.constrains as a second
line. Residual risk accepted in V1: two simultaneous activations are
not protected by a partial SQL index; yard use is single-operator.
"""
import logging
import re
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

MONTH_RE = re.compile(r'^[0-9]{4}-(0[1-9]|1[0-2])$')

CONTRACT_STATE_SELECTION = [
    ('draft', 'Draft'),
    ('active', 'Active'),
    ('suspended', 'Suspended'),
    ('terminated', 'Terminated'),
]

class MotorhomeStorageContract(models.Model):
    _name = 'motorhome.storage.contract'
    _description = 'Motorhome Storage Contract'
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(string='Reference', required=True, default='New',
                       copy=False, index=True)
    unit_id = fields.Many2one(
        comodel_name='motorhome.unit', string='Unit', required=True,
        ondelete='restrict', check_company=True)
    partner_id = fields.Many2one(
        comodel_name='res.partner', string='Owner',
        related='unit_id.owner_id', store=True, readonly=True)
    company_id = fields.Many2one(
        comodel_name='res.company', string='Company', required=True,
        default=lambda self: self.env.company, ondelete='restrict',
        index=True)
    currency_id = fields.Many2one(
        comodel_name='res.currency', string='Currency',
        related='company_id.currency_id', store=True, readonly=True)
    yard_location_id = fields.Many2one(
        comodel_name='motorhome.yard.location', string='Yard Location',
        ondelete='restrict', check_company=True,
        help='Required to activate or resume the contract.')
    start_date = fields.Date(
        string='Start Date', required=True,
        default=lambda self: fields.Date.context_today(self))
    end_date = fields.Date(string='End Date')
    monthly_price = fields.Monetary(
        string='Monthly Price', required=True, default=0.0,
        currency_field='currency_id')
    service_product_id = fields.Many2one(
        comodel_name='product.product', string='Storage Service Product',
        ondelete='restrict',
        help='Product carried by the monthly storage invoice lines.')
    state = fields.Selection(
        selection=CONTRACT_STATE_SELECTION, string='State',
        required=True, default='draft')
    task_line_ids = fields.One2many(
        comodel_name='motorhome.storage.line', inverse_name='contract_id',
        string='Task Lines')
    invoice_ids = fields.One2many(
        comodel_name='account.move', inverse_name='storage_contract_id',
        string='Storage Invoices')
    notes = fields.Text(string='Notes')

    _storage_contract_company_name_unique = models.Constraint(
        'unique(company_id, name)',
        'This contract already exists in this company.',
    )

    # ------------------------------------------------------------------
    # Guards: company coherence, dates, amounts (sequence handled here)
    # ------------------------------------------------------------------
    def _check_unit_company(self, unit_id, company_id):
        if not unit_id:
            return
        unit = self.env['motorhome.unit'].browse(unit_id)
        if unit and unit.company_id.id != company_id:
            raise ValidationError(_(
                'The unit belongs to another company than the storage '
                'contract company.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            company_id = vals.get('company_id') or self.env.company.id
            self._check_unit_company(vals.get('unit_id'), company_id)
            # Stored related partner: inherit explicitly at create.
            if vals.get('unit_id') and not vals.get('partner_id'):
                vals['partner_id'] = self.env['motorhome.unit'].browse(
                    vals['unit_id']).owner_id.id or False
            if not vals.get('currency_id'):
                vals['currency_id'] = self.env['res.company'].browse(
                    company_id).currency_id.id or False
            if not vals.get('name') or vals.get('name') == 'New':
                sequence = self.env['ir.sequence'].next_by_code(
                    'motorhome.storage.contract')
                if sequence:
                    vals['name'] = sequence
            # Occupancy pre-check for contracts created directly active.
            if vals.get('state') == 'active' and \
                    vals.get('yard_location_id'):
                self._check_location_free(
                    vals['yard_location_id'], company_id, exclude_ids=())
        result = super().create(vals_list)
        # Two contracts created active on the same location in one batch
        # pass the pre-check one by one; the constrains below re-checks
        # the freshly created records and aborts the whole batch.
        return result

    def write(self, vals):
        if {'unit_id', 'company_id', 'yard_location_id', 'state'} & set(
                vals.keys()):
            for record in self:
                company_id = vals.get('company_id', record.company_id.id)
                self._check_unit_company(
                    vals.get('unit_id', record.unit_id.id), company_id)
                effective_state = vals.get('state', record.state)
                effective_yard = vals.get(
                    'yard_location_id', record.yard_location_id.id)
                if effective_state == 'active' and effective_yard:
                    if len(self) > 1:
                        raise ValidationError(_(
                            'Several active contracts cannot share one '
                            'yard location.'))
                    self._check_location_free(
                        effective_yard, company_id,
                        exclude_ids=record.ids)
        return super().write(vals)

    @api.constrains('unit_id', 'company_id')
    def _constrains_unit_company(self):
        for contract in self:
            self._check_unit_company(
                contract.unit_id.id, contract.company_id.id)

    @api.constrains('start_date', 'end_date')
    def _constrains_dates(self):
        for contract in self:
            if contract.end_date and contract.start_date and \
                    contract.end_date < contract.start_date:
                raise ValidationError(_(
                    'The end date cannot be before the start date.'))

    @api.constrains('monthly_price')
    def _constrains_monthly_price(self):
        for contract in self:
            if contract.monthly_price < 0:
                raise ValidationError(_(
                    'The monthly price cannot be negative.'))

    # ------------------------------------------------------------------
    # Yard occupancy (spec 6.2, AC6): atomic refusal before any write
    # ------------------------------------------------------------------
    def _check_location_free(self, yard_location_id, company_id,
                             exclude_ids=()):
        occupant = self.env['motorhome.storage.contract'].search([
            ('state', '=', 'active'),
            ('company_id', '=', company_id),
            ('yard_location_id', '=', yard_location_id),
            ('id', 'not in', list(exclude_ids)),
        ], limit=1)
        if occupant:
            yard = self.env['motorhome.yard.location'].browse(
                yard_location_id)
            raise ValidationError(_(
                'Location %s already occupied by unit %s (contract %s).',
                yard.name or yard_location_id,
                occupant.unit_id.serial_number or occupant.unit_id.id,
                occupant.name))

    @api.constrains('yard_location_id', 'state', 'company_id')
    def _constrains_location_free(self):
        for contract in self:
            if contract.state == 'active' and contract.yard_location_id:
                self._check_location_free(
                    contract.yard_location_id.id, contract.company_id.id,
                    exclude_ids=contract.ids)

    # ------------------------------------------------------------------
    # Workflow (spec 9.2)
    # ------------------------------------------------------------------
    def _check_activation_gates(self):
        self.ensure_one()
        if not self.yard_location_id:
            raise ValidationError(_(
                'Select a yard location before activating this contract.'))
        if self.monthly_price <= 0:
            raise ValidationError(_(
                'The monthly price must be greater than 0 to activate '
                'this contract.'))
        if self.end_date and self.start_date and \
                self.end_date < self.start_date:
            raise ValidationError(_(
                'The end date cannot be before the start date.'))
        self._check_location_free(
            self.yard_location_id.id, self.company_id.id,
            exclude_ids=self.ids)

    def action_activate(self):
        for contract in self:
            if contract.state not in ('draft', 'suspended'):
                raise ValidationError(_(
                    'Only a draft or suspended contract can be activated.'))
            contract._check_activation_gates()
            contract.state = 'active'
        return True

    def action_suspend(self):
        for contract in self:
            if contract.state != 'active':
                raise ValidationError(_(
                    'Only an active contract can be suspended.'))
            contract.state = 'suspended'
        return True

    def action_resume(self):
        for contract in self:
            if contract.state != 'suspended':
                raise ValidationError(_(
                    'Only a suspended contract can be resumed.'))
            contract._check_activation_gates()
            contract.state = 'active'
        return True

    def action_terminate(self):
        for contract in self:
            if contract.state not in ('active', 'suspended'):
                raise ValidationError(_(
                    'Only an active or suspended contract can be '
                    'terminated.'))
            contract.state = 'terminated'
        return True

    def action_generate_invoice(self):
        self.ensure_one()
        return self.generate_monthly_invoice()

    # ------------------------------------------------------------------
    # Checklist task generation (spec 9.2)
    # ------------------------------------------------------------------
    def _apply_tasks_from_template(self, task_type):
        self.ensure_one()
        if any(line.task_type == task_type for line in self.task_line_ids):
            raise ValidationError(_(
                'Tasks of this type already exist on this contract.'))
        template = self.env['motorhome.checklist.template'].search([
            ('scope', '=', task_type),
            ('company_id', '=', self.company_id.id),
        ], order='id', limit=1)
        if not template:
            raise ValidationError(_(
                'No checklist template found for scope %s in this '
                'company. Create one in Configuration first.', task_type))
        lines_vals = [{
            'contract_id': self.id,
            'sequence': item.sequence,
            'task_type': task_type,
            'name': item.name,
            'is_done': False,
        } for item in template.item_ids.sorted(
            key=lambda item: (item.sequence, item.id))]
        if lines_vals:
            self.env['motorhome.storage.line'].create(lines_vals)
        return True

    def action_apply_winterization_tasks(self):
        for contract in self:
            contract._apply_tasks_from_template('winterization')
        return True

    def action_apply_recommissioning_tasks(self):
        for contract in self:
            contract._apply_tasks_from_template('recommissioning')
        return True

    # ------------------------------------------------------------------
    # Monthly storage invoice (spec 7.5, AC4): idempotent draft, never
    # posted. A contract started mid-month is billed the next month.
    # ------------------------------------------------------------------
    @staticmethod
    def _month_first_day(billing_month):
        year = int(billing_month[0:4])
        month = int(billing_month[5:7])
        return date(year, month, 1)

    def _is_eligible_for_month(self, first_day):
        if self.start_date and self.start_date > first_day:
            return False
        if self.end_date and self.end_date < first_day:
            return False
        return True

    def generate_monthly_invoice(self, billing_month=None):
        self.ensure_one()
        if self.state != 'active':
            raise ValidationError(_(
                'Monthly invoices can only be generated for active '
                'contracts.'))
        if billing_month:
            if not isinstance(billing_month, str) or \
                    not MONTH_RE.match(billing_month):
                raise ValidationError(_(
                    'The billing month must use format YYYY-MM.'))
        else:
            today = fields.Date.context_today(self)
            billing_month = today.strftime('%Y-%m')
        first_day = self._month_first_day(billing_month)
        if not self._is_eligible_for_month(first_day):
            return False
        move_model = self.env['account.move']
        existing = move_model.search([
            ('storage_contract_id', '=', self.id),
            ('storage_billing_month', '=', billing_month),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if existing:
            return existing
        journal = move_model._motorhome_get_sale_journal(self.company_id)
        account = move_model._motorhome_resolve_income_account(
            self.service_product_id, self.company_id)
        description = 'Gardiennage %s — %s — emplacement %s' % (
            self.unit_id.serial_number or '',
            billing_month,
            self.yard_location_id.name or '-')
        line_vals = {
            'product_id': self.service_product_id.id or False,
            'name': description,
            'quantity': 1.0,
            'price_unit': self.monthly_price,
            'account_id': account.id,
            'tax_ids': [fields.Command.set([])],
        }
        move = move_model.create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'journal_id': journal.id,
            'invoice_date': first_day,
            'ref': self.name,
            'storage_contract_id': self.id,
            'storage_billing_month': billing_month,
            'invoice_line_ids': [fields.Command.create(line_vals)],
        })
        return move

    @api.model
    def cron_generate_monthly_invoices(self):
        """Daily trigger, acts only on the 1st (spec 8.3). One failing
        contract (missing journal/account) is logged and skipped; the
        following contracts are still processed. Created drafts only."""
        today = fields.Date.context_today(self.env.user)
        if today.day != 1:
            return 0
        billing_month = today.strftime('%Y-%m')
        first_day = date(today.year, today.month, 1)
        created = 0
        for company in self.env['res.company'].search(
                [('active', '=', True)]):
            contracts = self.with_company(company).search([
                ('company_id', '=', company.id),
                ('state', '=', 'active'),
            ])
            for contract in contracts:
                if not contract._is_eligible_for_month(first_day):
                    continue
                try:
                    move = contract.generate_monthly_invoice(billing_month)
                except ValidationError:
                    _logger.exception(
                        'Motorhome storage invoice skipped for contract '
                        '%s (month %s): configuration error.',
                        contract.name, billing_month)
                    continue
                if move and move.state == 'draft':
                    # Count only freshly created drafts, not existing ones
                    # returned by the idempotent existence check.
                    if move.create_date and \
                            move.create_date.date() == today:
                        created += 1
        return created

    # ------------------------------------------------------------------
    # Prints (spec 11.3). config=False avoids the layout wizard.
    # ------------------------------------------------------------------
    def _print_storage_voucher(self, voucher_type=None):
        self.ensure_one()
        month = fields.Date.context_today(self).strftime('%Y-%m')
        data = {'billing_month': month}
        if voucher_type:
            data['voucher_type'] = voucher_type
        action = self.env.ref(
            'motorhome_dealer_manager.report_motorhome_storage_voucher')
        return action.report_action(self, data=data, config=False)

    def action_print_winterization(self):
        return self._print_storage_voucher('winterization')

    def action_print_recommissioning(self):
        return self._print_storage_voucher('recommissioning')

    def action_print_storage_voucher(self):
        return self._print_storage_voucher()

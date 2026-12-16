# -*- coding: utf-8 -*-
"""Serialized motorhome unit (spec sections 5.3, 6.2, 7.1, 7.2, 8.2)."""
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

DUE_STATUS_SELECTION = [
    ('ok', 'OK'),
    ('soon', 'Due soon'),
    ('overdue', 'Overdue'),
    ('unknown', 'Unknown'),
]
DUE_STATUSES = ['ok', 'soon', 'overdue', 'unknown']

class MotorhomeUnit(models.Model):
    _name = 'motorhome.unit'
    _description = 'Motorhome Unit'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'serial_number'
    _order = 'company_id, serial_number'
    _check_company_auto = True

    serial_number = fields.Char(
        string='Habitation Serial Number', required=True, index=True,
        help='Cell (habitation) serial number, unique per company, '
             'case-insensitive.')
    vin = fields.Char(
        string='VIN', index=True,
        help='Vehicle identification number. Unique per company when set; '
             'several units without VIN are allowed.')
    manufacturer = fields.Char(string='Manufacturer', required=True)
    model_name = fields.Char(string='Model', required=True)
    model_year = fields.Integer(string='Model Year')
    registration_plate = fields.Char(string='Registration Plate')
    sale_date = fields.Date(string='Sale Date')
    owner_id = fields.Many2one(
        comodel_name='res.partner', string='Owner', required=True,
        ondelete='restrict', check_company=True)
    owner_email = fields.Char(
        string='Owner Email', related='owner_id.email', readonly=True)
    user_id = fields.Many2one(
        comodel_name='res.users', string='Sales / Service Advisor',
        default=lambda self: self.env.user)
    company_id = fields.Many2one(
        comodel_name='res.company', string='Company', required=True,
        default=lambda self: self.env.company, ondelete='restrict',
        index=True)
    engine_interval_months = fields.Integer(
        string='Engine Interval (months)', required=True, default=12,
        help='Engine service interval; copied from the company default '
             'at creation when not given explicitly.')
    habitation_interval_months = fields.Integer(
        string='Habitation Interval (months)', required=True, default=12,
        help='Habitation service interval; copied from the company '
             'default at creation when not given explicitly.')
    last_engine_service_date = fields.Date(string='Last Engine Service')
    last_habitation_service_date = fields.Date(
        string='Last Habitation Service')
    next_engine_due_date = fields.Date(
        string='Next Engine Due Date', compute='_compute_next_due_dates',
        store=True)
    next_habitation_due_date = fields.Date(
        string='Next Habitation Due Date',
        compute='_compute_next_due_dates', store=True)
    engine_due_status = fields.Selection(
        selection=DUE_STATUS_SELECTION, string='Engine Due Status',
        compute='_compute_engine_due_status',
        search='_search_engine_due_status', required=True, default='unknown')
    habitation_due_status = fields.Selection(
        selection=DUE_STATUS_SELECTION, string='Habitation Due Status',
        compute='_compute_habitation_due_status',
        search='_search_habitation_due_status', required=True,
        default='unknown')
    repair_order_ids = fields.One2many(
        comodel_name='motorhome.repair.order', inverse_name='unit_id',
        string='Repair Orders')
    storage_contract_ids = fields.One2many(
        comodel_name='motorhome.storage.contract', inverse_name='unit_id',
        string='Storage Contracts')
    warranty_claim_ids = fields.One2many(
        comodel_name='motorhome.warranty.claim', inverse_name='unit_id',
        string='Warranty Claims')
    last_campaign_date = fields.Date(
        string='Last Campaign Date', readonly=True)
    last_campaign_key = fields.Char(
        string='Last Campaign Key', readonly=True, index=True)
    notes = fields.Text(string='Notes')

    _unit_serial_company_unique = models.Constraint(
        'unique(company_id, serial_number)',
        'This body serial number already exists in this company.',
    )
    _unit_vin_company_unique = models.Constraint(
        'unique(company_id, vin)',
        'This VIN already exists in this company.',
    )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _lead_days(company):
        lead = company.motorhome_campaign_lead_days if company else False
        return 30 if lead is False else lead

    @staticmethod
    def _normalize_code(value):
        if not value:
            return False
        normalized = str(value).strip().upper()
        return normalized or False

    def _find_duplicate_code(self, company_id, field, normalized_value,
                             exclude_ids=()):
        """Case-insensitive duplicate search limited to one company."""
        if not normalized_value:
            return False
        candidates = self.env['motorhome.unit'].search([
            ('company_id', '=', company_id),
            ('id', 'not in', list(exclude_ids)),
        ])
        for candidate in candidates:
            if self._normalize_code(candidate[field]) == normalized_value:
                return candidate
        return False

    def _check_owner_company(self, owner_id, company_id):
        if not owner_id:
            return
        partner = self.env['res.partner'].browse(owner_id)
        if partner.company_id and partner.company_id.id != company_id:
            raise ValidationError(_(
                'The owner partner belongs to another company than the '
                'unit company.'))

    # ------------------------------------------------------------------
    # Pre-create / pre-write guards (spec 6.2), constrains as second line
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        seen_serials = set()
        seen_vins = set()
        for vals in vals_list:
            company_id = vals.get('company_id') or self.env.company.id
            company = self.env['res.company'].browse(company_id)
            if not company.exists():
                company = self.env.company
                company_id = company.id
            serial = self._normalize_code(vals.get('serial_number'))
            if not serial:
                raise ValidationError(_(
                    'A habitation serial number is required.'))
            vals['serial_number'] = serial
            vin = self._normalize_code(vals.get('vin'))
            vals['vin'] = vin
            serial_key = (company_id, serial)
            if serial_key in seen_serials:
                raise ValidationError(_(
                    'This body serial number already exists in this '
                    'company. (%s)', serial))
            seen_serials.add(serial_key)
            if vin:
                vin_key = (company_id, vin)
                if vin_key in seen_vins:
                    raise ValidationError(_(
                        'This VIN already exists in this company. (%s)', vin))
                seen_vins.add(vin_key)
            if self._find_duplicate_code(company_id, 'serial_number',
                                         serial):
                raise ValidationError(_(
                    'This body serial number already exists in this '
                    'company. (%s)', serial))
            if vin and self._find_duplicate_code(company_id, 'vin', vin):
                raise ValidationError(_(
                    'This VIN already exists in this company. (%s)', vin))
            # Defaults from the company only when the key is absent:
            # explicit values (even False/0) are never overwritten here;
            # 0 intervals are rejected by the check below.
            if 'engine_interval_months' not in vals:
                vals['engine_interval_months'] = (
                    company.motorhome_default_engine_interval_months)
            if 'habitation_interval_months' not in vals:
                vals['habitation_interval_months'] = (
                    company.motorhome_default_habitation_interval_months)
            if vals.get('engine_interval_months') is not None and \
                    vals['engine_interval_months'] <= 0:
                raise ValidationError(_(
                    'The engine interval must be greater than 0.'))
            if vals.get('habitation_interval_months') is not None and \
                    vals['habitation_interval_months'] <= 0:
                raise ValidationError(_(
                    'The habitation interval must be greater than 0.'))
            if 'last_engine_service_date' not in vals and \
                    vals.get('sale_date'):
                vals['last_engine_service_date'] = vals['sale_date']
            if 'last_habitation_service_date' not in vals and \
                    vals.get('sale_date'):
                vals['last_habitation_service_date'] = vals['sale_date']
            year = vals.get('model_year')
            if year and not 1900 <= year <= 2100:
                raise ValidationError(_(
                    'The model year must be between 1900 and 2100.'))
            if vals.get('owner_id'):
                self._check_owner_company(vals['owner_id'], company_id)
        return super().create(vals_list)

    def write(self, vals):
        watched = {'serial_number', 'vin', 'owner_id', 'company_id',
                   'engine_interval_months', 'habitation_interval_months',
                   'model_year'}
        if watched & set(vals.keys()):
            if 'serial_number' in vals:
                serial = self._normalize_code(vals.get('serial_number'))
                if not serial:
                    raise ValidationError(_(
                        'A habitation serial number is required.'))
                vals['serial_number'] = serial
                if len(self) > 1:
                    raise ValidationError(_(
                        'This body serial number already exists in this '
                        'company. (%s)', serial))
            if 'vin' in vals:
                vals['vin'] = self._normalize_code(vals.get('vin'))
            for record in self:
                company_id = vals.get('company_id', record.company_id.id)
                serial = vals.get(
                    'serial_number',
                    self._normalize_code(record.serial_number))
                if serial and self._find_duplicate_code(
                        company_id, 'serial_number', serial,
                        exclude_ids=self.ids):
                    raise ValidationError(_(
                        'This body serial number already exists in this '
                        'company. (%s)', serial))
                vin = vals.get('vin', self._normalize_code(record.vin)) \
                    if 'vin' in vals else self._normalize_code(record.vin)
                if vin and self._find_duplicate_code(
                        company_id, 'vin', vin, exclude_ids=self.ids):
                    raise ValidationError(_(
                        'This VIN already exists in this company. (%s)', vin))
                owner_id = vals.get('owner_id', record.owner_id.id)
                if owner_id:
                    self._check_owner_company(owner_id, company_id)
                engine_interval = vals.get(
                    'engine_interval_months', record.engine_interval_months)
                if engine_interval is not None and engine_interval <= 0:
                    raise ValidationError(_(
                        'The engine interval must be greater than 0.'))
                habitation_interval = vals.get(
                    'habitation_interval_months',
                    record.habitation_interval_months)
                if habitation_interval is not None and \
                        habitation_interval <= 0:
                    raise ValidationError(_(
                        'The habitation interval must be greater than 0.'))
                year = vals.get('model_year', record.model_year)
                if year and not 1900 <= year <= 2100:
                    raise ValidationError(_(
                        'The model year must be between 1900 and 2100.'))
        return super().write(vals)

    @api.constrains('serial_number', 'vin', 'company_id', 'owner_id',
                    'engine_interval_months', 'habitation_interval_months',
                    'model_year')
    def _constrains_unit_rules(self):
        for record in self:
            serial = self._normalize_code(record.serial_number)
            if not serial:
                raise ValidationError(_(
                    'A habitation serial number is required.'))
            if self._find_duplicate_code(
                    record.company_id.id, 'serial_number', serial,
                    exclude_ids=record.ids):
                raise ValidationError(_(
                    'This body serial number already exists in this '
                    'company. (%s)', serial))
            vin = self._normalize_code(record.vin)
            if vin and self._find_duplicate_code(
                    record.company_id.id, 'vin', vin,
                    exclude_ids=record.ids):
                raise ValidationError(_(
                    'This VIN already exists in this company. (%s)', vin))
            if record.engine_interval_months <= 0:
                raise ValidationError(_(
                    'The engine interval must be greater than 0.'))
            if record.habitation_interval_months <= 0:
                raise ValidationError(_(
                    'The habitation interval must be greater than 0.'))
            if record.model_year and \
                    not 1900 <= record.model_year <= 2100:
                raise ValidationError(_(
                    'The model year must be between 1900 and 2100.'))
            if record.owner_id:
                self._check_owner_company(
                    record.owner_id.id, record.company_id.id)

    # ------------------------------------------------------------------
    # Next due dates (stored compute, calendar months, spec 7.1)
    # ------------------------------------------------------------------
    @staticmethod
    def _next_due_date(base_date, interval_months):
        if base_date and interval_months and interval_months > 0:
            return base_date + relativedelta(months=interval_months)
        return False

    @api.depends('sale_date', 'last_engine_service_date',
                 'last_habitation_service_date', 'engine_interval_months',
                 'habitation_interval_months')
    def _compute_next_due_dates(self):
        for unit in self:
            unit.next_engine_due_date = self._next_due_date(
                unit.last_engine_service_date or unit.sale_date,
                unit.engine_interval_months)
            unit.next_habitation_due_date = self._next_due_date(
                unit.last_habitation_service_date or unit.sale_date,
                unit.habitation_interval_months)

    # ------------------------------------------------------------------
    # Due status (non-stored compute + explicit search=, spec 7.2)
    # ------------------------------------------------------------------
    @staticmethod
    def _status_for_date(due_date, today, lead_days):
        if not due_date:
            return 'unknown'
        if due_date < today:
            return 'overdue'
        if due_date <= today + timedelta(days=lead_days):
            return 'soon'
        return 'ok'

    @api.depends('next_engine_due_date', 'company_id')
    def _compute_engine_due_status(self):
        for unit in self:
            unit.engine_due_status = self._status_for_date(
                unit.next_engine_due_date,
                fields.Date.context_today(unit),
                self._lead_days(unit.company_id))

    @api.depends('next_habitation_due_date', 'company_id')
    def _compute_habitation_due_status(self):
        for unit in self:
            unit.habitation_due_status = self._status_for_date(
                unit.next_habitation_due_date,
                fields.Date.context_today(unit),
                self._lead_days(unit.company_id))

    @staticmethod
    def _status_term(date_field, status, today, limit):
        if status == 'unknown':
            return [(date_field, '=', False)]
        if status == 'overdue':
            return [(date_field, '<', today)]
        if status == 'soon':
            return ['&', (date_field, '>=', today),
                    (date_field, '<=', limit)]
        return [(date_field, '>', limit)]

    @classmethod
    def _union_terms(cls, terms):
        if not terms:
            return [('id', 'in', [])]
        result = terms[0]
        for term in terms[1:]:
            result = ['|'] + result + term
        return result

    def _search_due_status(self, operator, value, date_field):
        today = fields.Date.context_today(self.env.user)
        limit = today + timedelta(days=self._lead_days(self.env.company))
        if operator == '=':
            if value not in DUE_STATUSES:
                return [('id', 'in', [])]
            return self._status_term(date_field, value, today, limit)
        if operator == 'in':
            values = [v for v in (value or []) if v in DUE_STATUSES]
            if not values:
                return [('id', 'in', [])]
            return self._union_terms([
                self._status_term(date_field, v, today, limit)
                for v in values])
        if operator in ('!=', 'not in'):
            values = [value] if operator == '!=' else list(value or [])
            complement = [s for s in DUE_STATUSES if s not in values]
            if not complement:
                return [('id', 'in', [])]
            domain = self._union_terms([
                self._status_term(date_field, v, today, limit)
                for v in complement])
            # Stored next dates only: no nested compute search here.
            matching_ids = self.search(domain).ids
            return [('id', 'in', matching_ids)]
        return [('id', 'in', [])]

    def _search_engine_due_status(self, operator, value):
        return self._search_due_status(
            operator, value, 'next_engine_due_date')

    def _search_habitation_due_status(self, operator, value):
        return self._search_due_status(
            operator, value, 'next_habitation_due_date')

    # ------------------------------------------------------------------
    # Smart buttons (spec section 12)
    # ------------------------------------------------------------------
    def action_view_repair_orders(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Repair Orders'),
            'res_model': 'motorhome.repair.order',
            'view_mode': 'list,form,kanban,calendar',
            'domain': [('unit_id', '=', self.id)],
            'context': {'default_unit_id': self.id},
        }

    def action_view_storage_contracts(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Storage Contracts'),
            'res_model': 'motorhome.storage.contract',
            'view_mode': 'list,form,calendar',
            'domain': [('unit_id', '=', self.id)],
            'context': {'default_unit_id': self.id},
        }

    def action_view_warranty_claims(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Warranty Claims'),
            'res_model': 'motorhome.warranty.claim',
            'view_mode': 'list,form,kanban',
            'domain': [('unit_id', '=', self.id)],
            'context': {'default_unit_id': self.id},
        }

    def action_print_annual_attestation(self):
        """Print the latest done/invoiced annual service order."""
        self.ensure_one()
        order = self.env['motorhome.repair.order'].search([
            ('unit_id', '=', self.id),
            ('order_type', '=', 'annual_service'),
            ('state', 'in', ['done', 'invoiced']),
        ], order='id desc', limit=1)
        if not order:
            raise ValidationError(_(
                'No completed annual service order found for this unit: '
                'no attestation can be printed.'))
        action = self.env.ref(
            'motorhome_dealer_manager.report_motorhome_annual_attestation')
        return action.report_action(order, config=False)

    # ------------------------------------------------------------------
    # Annual campaign (spec 8.2): overdue included, anti-duplicate key
    # ------------------------------------------------------------------
    @api.model
    def _send_campaign_for_unit(self, unit):
        """Create the follow-up activity for one due unit (idempotent)."""
        if not unit:
            return False
        today = fields.Date.context_today(unit)
        limit = today + timedelta(days=self._lead_days(unit.company_id))
        engine_due = unit.next_engine_due_date and \
            unit.next_engine_due_date <= limit
        habitation_due = unit.next_habitation_due_date and \
            unit.next_habitation_due_date <= limit
        if not engine_due and not habitation_due:
            return False
        campaign_key = 'engine:%s|habitation:%s' % (
            unit.next_engine_due_date.isoformat() if engine_due else '',
            unit.next_habitation_due_date.isoformat()
            if habitation_due else '')
        if unit.last_campaign_key == campaign_key:
            return False
        note_lines = [
            _('%s — %s', unit.serial_number,
              unit.owner_id.display_name or ''),
        ]
        if engine_due:
            due = unit.next_engine_due_date
            note_lines.append(
                _('Engine: %s (%s)', due.isoformat(),
                  _('en retard') if due < today else
                  _('dans %s jours', (due - today).days)))
        if habitation_due:
            due = unit.next_habitation_due_date
            note_lines.append(
                _('Habitation: %s (%s)', due.isoformat(),
                  _('en retard') if due < today else
                  _('dans %s jours', (due - today).days)))
        env = unit.env
        activity_type = env.ref(
            'mail.mail_activity_data_todo', raise_if_not_found=False) or \
            env['mail.activity.type'].search([], limit=1)
        user = unit.user_id or env.user
        if not user or not user.active:
            admin = env.ref('base.user_admin', raise_if_not_found=False)
            if admin and admin.active:
                user = admin
        model_record = env['ir.model'].search(
            [('model', '=', 'motorhome.unit')], limit=1)
        activity = env['mail.activity'].create({
            'activity_type_id': activity_type.id if activity_type else False,
            'res_model_id': model_record.id if model_record else False,
            'res_id': unit.id,
            'summary': _('Annual service reminder'),
            'note': '<br/>'.join(note_lines),
            'date_deadline': today,
            'user_id': user.id if user else env.user.id,
        })
        unit.last_campaign_key = campaign_key
        unit.last_campaign_date = today
        return activity

    @api.model
    def cron_annual_campaign(self):
        """Daily campaign: one activity per due unit per due-key."""
        created = 0
        for company in self.env['res.company'].search(
                [('active', '=', True)]):
            today = fields.Date.context_today(self.env.user)
            limit = today + timedelta(days=self._lead_days(company))
            units = self.with_company(company).search([
                ('company_id', '=', company.id),
                '|',
                ('next_engine_due_date', '<=', limit),
                ('next_habitation_due_date', '<=', limit),
            ])
            for unit in units:
                if self._send_campaign_for_unit(unit):
                    created += 1
        return created

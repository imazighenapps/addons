# -*- coding: utf-8 -*-
import html
import logging
from datetime import datetime, time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

EQUIPMENT_CATEGORIES = [
    ('wheelchair', 'Manual wheelchair'),
    ('electric_wheelchair', 'Electric wheelchair'),
    ('hospital_bed', 'Medical bed'),
    ('oxygen_concentrator', 'Oxygen concentrator'),
    ('patient_lift', 'Patient lift'),
    ('walker', 'Walker'),
    ('other', 'Other'),
]

EQUIPMENT_STATUSES = [
    ('available', 'Available'),
    ('at_customer', 'At customer'),
    ('in_maintenance', 'In maintenance'),
    ('decontamination', 'In decontamination'),
    ('retired', 'Retired'),
]

MANAGER_GROUP = 'mobility_equipment_rental_manager.mobility_rental_group_manager'


def _mob_send_alert_mail(env, email_to, email_from, subject, body_text):
    """Create a mail.mail directly (no template, no company_id: the field
    does not exist on mail.mail). body_text is plain text, escaped here."""
    body_html = '<p>%s</p>' % html.escape(body_text).replace('\n', '<br/>')
    return env['mail.mail'].create({
        'email_to': email_to,
        'email_from': email_from or False,
        'subject': subject,
        'body_html': body_html,
    })


def _mob_notify(env, record, email_to, email_from, subject, body_text):
    """Send an alert mail, or fall back to a chatter note on the record
    when the recipient has no e-mail address."""
    if email_to:
        _mob_send_alert_mail(env, email_to, email_from, subject, body_text)
        return True
    if record:
        record.message_post(body=body_text)
    return False


class MobEquipment(models.Model):
    _name = 'mob.equipment'
    _description = 'Mobility Equipment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'serial_number, id'

    name = fields.Char(required=True)
    serial_number = fields.Char(required=True)
    category = fields.Selection(
        EQUIPMENT_CATEGORIES, required=True, default='other', index=True)
    brand = fields.Char()
    model = fields.Char()
    brand_model = fields.Char(compute='_compute_brand_model', store=True)
    status = fields.Selection(
        EQUIPMENT_STATUSES, required=True, default='available', index=True,
        readonly=True)
    status_since_date = fields.Date(
        required=True, default=fields.Date.today, readonly=True)
    depot_id = fields.Many2one(
        'res.partner', string='Depot', ondelete='set null', index=True)
    depot_notes = fields.Char()
    current_partner_id = fields.Many2one(
        'res.partner', string='Current Beneficiary', readonly=True)
    current_contract_id = fields.Many2one(
        'mob.contract', string='Current Contract', readonly=True)
    current_delivery_date = fields.Date(string='Current Delivery Date',
                                        readonly=True)
    purchase_date = fields.Date()
    next_maintenance_date = fields.Date(index=True)
    last_maintenance_date = fields.Date(
        compute='_compute_last_maintenance_date', store=True)
    last_decontamination_date = fields.Date(
        compute='_compute_last_decontamination_date', store=True)
    maintenance_interval_days = fields.Integer(
        required=True, default=0,
        help='Scheduled maintenance interval in days for this equipment. '
             'Also used as the at-customer aging alert threshold. '
             '0 means no automatic scheduling and no aging alert.')
    hour_counter = fields.Integer(default=0)
    aging_alert_sent = fields.Boolean(default=False, readonly=True)
    contract_line_ids = fields.One2many('mob.contract.line', 'equipment_id')
    delivery_line_ids = fields.One2many('mob.delivery.line', 'equipment_id')
    maintenance_ids = fields.One2many('mob.maintenance', 'equipment_id')
    return_line_ids = fields.One2many('mob.return.line', 'equipment_id')
    decontamination_line_ids = fields.One2many(
        'mob.decontamination.line', 'equipment_id')
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        ondelete='restrict', index=True)
    active = fields.Boolean(default=True)
    notes = fields.Text()

    _sql_constraints = [
        ('mob_equipment_serial_company_unique',
         'UNIQUE(serial_number, company_id)',
         'An equipment with the same serial number already exists in '
         'this company.'),
        ('mob_equipment_interval_positive',
         'CHECK(maintenance_interval_days >= 0)',
         'The maintenance interval cannot be negative.'),
        ('mob_equipment_hour_counter_positive',
         'CHECK(hour_counter >= 0)',
         'The hour counter cannot be negative.'),
    ]

    # ------------------------------------------------------------- computes
    @api.depends('brand', 'model')
    def _compute_brand_model(self):
        for rec in self:
            rec.brand_model = ' '.join(
                part for part in [
                    (rec.brand or '').strip(), (rec.model or '').strip()]
                if part)

    @api.depends('maintenance_ids.state', 'maintenance_ids.done_date')
    def _compute_last_maintenance_date(self):
        for rec in self:
            dates = [m.done_date for m in rec.maintenance_ids
                     if m.state == 'done' and m.done_date]
            rec.last_maintenance_date = max(dates) if dates else False

    @api.depends('decontamination_line_ids.decontamination_id.state',
                 'decontamination_line_ids.decontamination_id.'
                 'decontamination_date')
    def _compute_last_decontamination_date(self):
        for rec in self:
            dates = []
            for line in rec.decontamination_line_ids:
                decon = line.decontamination_id
                if decon.state == 'certified' and decon.decontamination_date:
                    dates.append(decon.decontamination_date)
            rec.last_decontamination_date = max(dates) if dates else False

    # ------------------------------------------------------------ constraints
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('serial_number'):
                vals['serial_number'] = vals['serial_number'].strip() or False
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('serial_number'):
            vals = dict(vals)
            vals['serial_number'] = vals['serial_number'].strip() or False
        return super().write(vals)

    @api.constrains('serial_number', 'company_id')
    def _check_serial_unique(self):
        """Python mirror of the SQL unique(serial_number, company_id):
        _sql_constraints is ignored in Odoo 19/20."""
        for rec in self:
            serial = (rec.serial_number or '').strip()
            if not serial:
                continue
            duplicates = self.search([
                ('company_id', '=', rec.company_id.id),
                ('id', '!=', rec.id),
            ]).filtered(
                lambda r: (r.serial_number or '').strip() == serial)
            if duplicates:
                raise ValidationError(_(
                    'An equipment with serial number %s already exists '
                    'in this company.', serial))

    @api.constrains('maintenance_interval_days', 'hour_counter')
    def _check_non_negative(self):
        for rec in self:
            if rec.maintenance_interval_days < 0:
                raise ValidationError(_(
                    'The maintenance interval cannot be negative.'))
            if rec.hour_counter < 0:
                raise ValidationError(_(
                    'The hour counter cannot be negative.'))

    # --------------------------------------------------------- status central
    def _apply_status(self, new_status, partner=None, contract=None,
                      rental_start_date=None):
        """Single writing point for status / status_since_date / current_*.
        Called by deliveries, returns, decontaminations and the manual
        buttons below. Never write `status` anywhere else."""
        today = fields.Date.today()
        for rec in self:
            vals = {
                'status': new_status,
                'status_since_date': today,
            }
            if new_status == 'at_customer':
                vals.update({
                    'current_partner_id': partner.id if partner else False,
                    'current_contract_id': contract.id if contract else False,
                    'current_delivery_date': rental_start_date or today,
                    'aging_alert_sent': False,
                })
            else:
                vals.update({
                    'current_partner_id': False,
                    'current_contract_id': False,
                    'current_delivery_date': False,
                })
            rec.write(vals)
        return True

    def _check_manager(self):
        if not self.env.user.has_group(MANAGER_GROUP):
            raise ValidationError(_(
                'Only a Mobility Rental Manager can perform this action.'))

    # --------------------------------------------------------------- buttons
    def action_send_to_maintenance(self):
        for rec in self:
            if rec.status != 'available':
                raise ValidationError(_(
                    'Only an available equipment can be sent to '
                    'maintenance.'))
            rec._apply_status('in_maintenance')
            rec.message_post(body=_('Sent to maintenance.'))
        return True

    def action_return_to_available(self):
        for rec in self:
            if rec.status != 'in_maintenance':
                raise ValidationError(_(
                    'Only an equipment in maintenance can be returned '
                    'to available.'))
            if rec.maintenance_ids.filtered(
                    lambda m: m.state == 'in_progress'):
                raise ValidationError(_(
                    'Equipment %s has a maintenance visit in progress: '
                    'close the visit first.', rec.serial_number))
            rec._apply_status('available')
            rec.message_post(body=_('Returned to available.'))
        return True

    def action_retire(self):
        for rec in self:
            rec._check_manager()
            if rec.status in ('at_customer', 'retired'):
                raise ValidationError(_(
                    'Only an equipment that is neither at a customer '
                    'nor already retired can be retired.'))
            rec._apply_status('retired')
            rec.message_post(body=_('Retired from fleet.'))
        return True

    def action_return_to_service(self):
        for rec in self:
            rec._check_manager()
            if rec.status != 'retired':
                raise ValidationError(_(
                    'Only a retired equipment can be returned to '
                    'service.'))
            rec._apply_status('available')
            rec.message_post(body=_('Returned to service.'))
        return True

    # ----------------------------------------------------------- cron C5
    @api.model
    def cron_alert_at_customer_aging(self, today=None):
        today = today or fields.Date.today()
        equipments = self.search([
            ('status', '=', 'at_customer'),
            ('maintenance_interval_days', '>', 0),
            ('current_delivery_date', '!=', False),
            ('aging_alert_sent', '=', False),
        ])
        for rec in equipments:
            delivered = rec.current_delivery_date
            days = (today - delivered).days
            if days <= rec.maintenance_interval_days:
                continue
            has_recent = rec.maintenance_ids.filtered(
                lambda m: (
                    m.state in ('planned', 'in_progress')
                    and m.scheduled_date and m.scheduled_date >= today)
                or (m.state == 'done' and m.done_date
                    and m.done_date >= delivered))
            if has_recent:
                continue
            contract = rec.current_contract_id
            responsible = contract.user_id if contract else False
            email_to = responsible.email if responsible else False
            subject = _('Equipment at customer for %s days without '
                        'maintenance — %s') % (days, rec.serial_number)
            body = _(
                'Equipment %s (%s) has been at %s since %s (%s days), '
                'beyond its maintenance interval of %s days, with no '
                'maintenance scheduled or performed since the delivery.'
            ) % (rec.serial_number, rec.brand_model or rec.name,
                 rec.current_partner_id.name or '-',
                 delivered.isoformat(), days,
                 rec.maintenance_interval_days)
            _mob_notify(self.env, rec, email_to,
                        rec.company_id.email or False, subject, body)
            rec.write({'aging_alert_sent': True})
        return True

    # ----------------------------------------------------------- dashboard
    @api.model
    def get_dashboard_data(self):
        today = fields.Date.today()
        tomorrow = today + timedelta(days=1)
        day_start = datetime.combine(today, time.min)
        day_end = datetime.combine(tomorrow, time.min)
        company_domain = [('company_id', 'in', self.env.companies.ids)]

        def equip_count(status):
            return self.search_count(
                company_domain + [('status', '=', status)])

        due_domain = company_domain + [
            ('state', '=', 'planned'),
            ('planned_date', '>=', fields.Datetime.to_string(day_start)),
            ('planned_date', '<', fields.Datetime.to_string(day_end)),
        ]
        late_domain = company_domain + [
            ('state', '=', 'planned'),
            ('planned_date', '<', fields.Datetime.to_string(day_start)),
        ]
        maint_due_domain = company_domain + [
            ('state', 'in', ('planned', 'in_progress')),
            ('scheduled_date', '<=', today.isoformat()),
        ]
        maint_overdue_domain = company_domain + [
            ('state', 'in', ('planned', 'in_progress')),
            ('scheduled_date', '<', today.isoformat()),
        ]
        expiring_domain = company_domain + [
            ('state', '=', 'active'),
            ('end_date', '!=', False),
            ('end_date', '>=', today.isoformat()),
            ('end_date', '<=', (today + timedelta(days=30)).isoformat()),
        ]

        deliveries_due = self.env['mob.delivery'].search(
            due_domain, order='planned_date asc', limit=50)
        late_deliveries = self.env['mob.delivery'].search(
            late_domain, order='planned_date asc', limit=50)
        maintenances_due = self.env['mob.maintenance'].search(
            maint_due_domain, order='scheduled_date asc', limit=50)
        contracts_expiring = self.env['mob.contract'].search(
            expiring_domain, order='end_date asc', limit=50)

        period_current = today.strftime('%Y-%m')
        periods = self.env['mob.billing.period'].search(
            company_domain + [('period', '=', period_current),
                              ('invoice_id', '!=', False)])
        draft_moves = self.env['account.move'].search([
            ('id', 'in', periods.mapped('invoice_id').ids),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'draft'),
        ])
        currency = self.env.company.currency_id
        revenue = sum(draft_moves.mapped('amount_untaxed'))
        if currency:
            revenue = currency.round(revenue)

        return {
            'today': today.isoformat(),
            'period_current': period_current,
            'currency_code': currency.name if currency else False,
            'currency_symbol': currency.symbol if currency else False,
            'equipment_available_count': equip_count('available'),
            'equipment_at_customer_count': equip_count('at_customer'),
            'equipment_in_maintenance_count': equip_count('in_maintenance'),
            'equipment_in_decontamination_count': equip_count(
                'decontamination'),
            'equipment_retired_count': equip_count('retired'),
            'deliveries_due_today_count': self.env['mob.delivery'].
            search_count(due_domain),
            'deliveries_late_count': self.env['mob.delivery'].
            search_count(late_domain),
            'deliveries_due_today': [{
                'delivery_id': rec.id,
                'name': rec.name,
                'partner_name': rec.partner_id.name or '',
                'planned_date': fields.Datetime.to_string(rec.planned_date)
                if rec.planned_date else '',
                'technician_name': rec.technician_id.name or '',
                'equipment_count': rec.equipment_count,
            } for rec in deliveries_due],
            'late_deliveries': [{
                'delivery_id': rec.id,
                'name': rec.name,
                'partner_name': rec.partner_id.name or '',
                'planned_date': fields.Datetime.to_string(rec.planned_date)
                if rec.planned_date else '',
                'days_late': (today - rec.planned_date.date()).days
                if rec.planned_date else 0,
                'technician_name': rec.technician_id.name or '',
                'equipment_count': rec.equipment_count,
            } for rec in late_deliveries],
            'maintenances_due_count': self.env['mob.maintenance'].
            search_count(maint_due_domain),
            'maintenances_overdue_count': self.env['mob.maintenance'].
            search_count(maint_overdue_domain),
            'maintenances_due': [{
                'maintenance_id': rec.id,
                'name': rec.name,
                'equipment_serial': rec.equipment_id.serial_number or '',
                'partner_name': rec.partner_id.name or '',
                'scheduled_date': rec.scheduled_date.isoformat()
                if rec.scheduled_date else '',
                'maintenance_type': rec.maintenance_type,
            } for rec in maintenances_due],
            'contracts_active_count': self.env['mob.contract'].search_count(
                company_domain + [('state', '=', 'active')]),
            'contracts_expiring_30d_count': self.env['mob.contract'].
            search_count(expiring_domain),
            'contracts_expiring_30d': [{
                'contract_id': rec.id,
                'name': rec.name,
                'partner_name': rec.partner_id.name or '',
                'end_date': rec.end_date.isoformat() if rec.end_date else '',
                'monthly_total': float(rec.monthly_total),
            } for rec in contracts_expiring],
            'monthly_draft_count': len(draft_moves),
            'monthly_draft_revenue': float(revenue),
        }

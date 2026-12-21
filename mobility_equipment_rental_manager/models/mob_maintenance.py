# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .mob_equipment import _mob_notify

MAINTENANCE_TYPES = [
    ('preventive', 'Preventive maintenance'),
    ('repair', 'Repair'),
    ('exchange', 'Exchange'),
]


class MobMaintenance(models.Model):
    _name = 'mob.maintenance'
    _description = 'Mobility Equipment Maintenance'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'scheduled_date desc, id desc'

    name = fields.Char(readonly=True)
    equipment_id = fields.Many2one(
        'mob.equipment', required=True, ondelete='restrict', index=True)
    contract_id = fields.Many2one(
        'mob.contract', ondelete='set null', index=True)
    partner_id = fields.Many2one(
        'res.partner', compute='_compute_partner_id', store=True)
    equipment_serial = fields.Char(
        compute='_compute_equipment_serial',
        search='_search_equipment_serial')
    technician_id = fields.Many2one(
        'res.users', required=True, default=lambda self: self.env.user)
    maintenance_type = fields.Selection(
        MAINTENANCE_TYPES, required=True, default='preventive')
    scheduled_date = fields.Date(
        required=True, default=fields.Date.today, index=True)
    done_date = fields.Date()
    state = fields.Selection([
        ('planned', 'Planned'),
        ('in_progress', 'In progress'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], required=True, default='planned', index=True)
    problem_description = fields.Text()
    checklist_notes = fields.Text()
    checklist_done = fields.Boolean(default=False)
    resolution = fields.Text()
    overdue_alert_sent_date = fields.Date(readonly=True)
    is_overdue = fields.Boolean(
        compute='_compute_is_overdue', search='_search_is_overdue')
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        ondelete='restrict', index=True)
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'mob.maintenance') or _('New')
        return super().create(vals_list)

    @api.depends('contract_id.partner_id',
                 'equipment_id.current_partner_id')
    def _compute_partner_id(self):
        for rec in self:
            rec.partner_id = (
                rec.contract_id.partner_id or rec.equipment_id.
                current_partner_id or False)

    @api.depends('equipment_id.serial_number')
    def _compute_equipment_serial(self):
        for rec in self:
            rec.equipment_serial = rec.equipment_id.serial_number or False

    @api.model
    def _search_equipment_serial(self, operator, value):
        return [('equipment_id.serial_number', operator, value)]

    @api.depends('state', 'scheduled_date')
    def _compute_is_overdue(self):
        today = fields.Date.today()
        for rec in self:
            rec.is_overdue = bool(
                rec.state in ('planned', 'in_progress')
                and rec.scheduled_date and rec.scheduled_date < today)

    @api.model
    def _search_is_overdue(self, operator, value):
        today = fields.Date.today()
        overdue_domain = [('state', 'in', ('planned', 'in_progress')),
                          ('scheduled_date', '<', today)]
        truthy = value in (True, 1, '1', 'true', 'True')
        if operator in ('=', 'in') and truthy:
            return overdue_domain
        if operator == '=' and not truthy:
            return ['!'] + overdue_domain
        if operator == '!=':
            return (['!'] + overdue_domain) if truthy else overdue_domain
        return overdue_domain if truthy else ['!'] + overdue_domain

    @api.constrains('equipment_id', 'contract_id', 'company_id')
    def _check_company(self):
        for rec in self:
            if rec.equipment_id.company_id != rec.company_id:
                raise ValidationError(_(
                    'Equipment %s belongs to another company.',
                    rec.equipment_id.serial_number))
            if rec.contract_id and \
                    rec.contract_id.company_id != rec.company_id:
                raise ValidationError(_(
                    'Contract %s belongs to another company.',
                    rec.contract_id.name))

    # --------------------------------------------------------------- buttons
    def action_start(self):
        for rec in self:
            if rec.state != 'planned':
                raise ValidationError(_(
                    'Only a planned maintenance can be started.'))
            rec.state = 'in_progress'
            rec.message_post(body=_('Maintenance started.'))
        return True

    def action_done(self):
        for rec in self:
            if rec.state not in ('planned', 'in_progress'):
                raise ValidationError(_(
                    'Only a planned or in-progress maintenance can be '
                    'closed.'))
            if not rec.checklist_done:
                raise ValidationError(_(
                    'Checklist %s: tick the checklist as done before '
                    'closing the visit.', rec.name))
            if not (rec.resolution or '').strip():
                raise ValidationError(_(
                    'Visit %s: describe the resolution before closing.',
                    rec.name))
            done_date = rec.done_date or fields.Date.today()
            rec.write({'state': 'done', 'done_date': done_date})
            equipment = rec.equipment_id
            if equipment.status == 'in_maintenance':
                equipment._apply_status('available')
            # Visits at a customer keep the at_customer status (spec 5.5);
            # a closed exchange never swaps the contract equipment (E4).
            if equipment.maintenance_interval_days > 0:
                equipment.write({
                    'next_maintenance_date': done_date + timedelta(
                        days=equipment.maintenance_interval_days),
                })
            equipment.message_post(body=_(
                'Maintenance %s closed (%s).') % (
                    rec.name,
                    dict(MAINTENANCE_TYPES).get(rec.maintenance_type,
                                                 rec.maintenance_type)))
            rec.message_post(body=_('Maintenance closed.'))
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state not in ('planned', 'in_progress'):
                raise ValidationError(_(
                    'Only a planned or in-progress maintenance can be '
                    'cancelled.'))
            rec.state = 'cancelled'
            rec.message_post(body=_('Maintenance cancelled.'))
        return True

    # ----------------------------------------------------------- cron C3
    @api.model
    def cron_alert_overdue_maintenances(self, today=None):
        today = today or fields.Date.today()
        candidates = self.search([
            ('state', 'in', ('planned', 'in_progress')),
            ('scheduled_date', '<', today.isoformat()),
        ]).filtered(lambda r: r.overdue_alert_sent_date != today)
        for rec in candidates:
            subject = _('Overdue maintenance %s — %s') % (
                rec.name, rec.equipment_id.serial_number or '')
            type_label = dict(MAINTENANCE_TYPES).get(
                rec.maintenance_type, rec.maintenance_type)
            body = _(
                'Maintenance %s (%s) on equipment %s was planned on %s '
                'for %s and is still open.'
            ) % (rec.name, type_label,
                 rec.equipment_id.serial_number or '-',
                 rec.scheduled_date.isoformat() if rec.scheduled_date
                 else '-',
                 rec.partner_id.name or '-')
            _mob_notify(self.env, rec,
                        rec.technician_id.email if rec.technician_id
                        else False,
                        rec.company_id.email or False, subject, body)
            rec.write({'overdue_alert_sent_date': today})
        return True

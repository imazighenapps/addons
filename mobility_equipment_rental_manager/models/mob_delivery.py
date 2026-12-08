# -*- coding: utf-8 -*-
from datetime import datetime, time

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .mob_equipment import EQUIPMENT_CATEGORIES, _mob_notify


class MobDelivery(models.Model):
    _name = 'mob.delivery'
    _description = 'Mobility Equipment Delivery'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'planned_date desc, id desc'

    name = fields.Char(readonly=True)
    contract_id = fields.Many2one(
        'mob.contract', required=True, ondelete='restrict', index=True)
    partner_id = fields.Many2one(
        'res.partner', related='contract_id.partner_id', store=True,
        index=True)
    technician_id = fields.Many2one(
        'res.users', required=True, default=lambda self: self.env.user)
    planned_date = fields.Datetime(required=True, index=True)
    actual_date = fields.Datetime()
    access_instructions = fields.Text()
    signature_collected = fields.Boolean(default=False)
    signer_name = fields.Char()
    state = fields.Selection([
        ('planned', 'Planned'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ], required=True, default='planned', index=True)
    line_ids = fields.One2many('mob.delivery.line', 'delivery_id')
    equipment_count = fields.Integer(
        compute='_compute_equipment_count', store=True)
    late_alert_sent_date = fields.Date(readonly=True)
    is_late = fields.Boolean(
        compute='_compute_is_late', search='_search_is_late')
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        ondelete='restrict', index=True)
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'mob.delivery') or _('New')
            if not vals.get('company_id') and vals.get('contract_id'):
                contract = self.env['mob.contract'].browse(
                    vals['contract_id'])
                if contract:
                    vals['company_id'] = contract.company_id.id
        return super().create(vals_list)

    @api.depends('line_ids')
    def _compute_equipment_count(self):
        for rec in self:
            rec.equipment_count = len(rec.line_ids)

    @api.depends('state', 'planned_date')
    def _compute_is_late(self):
        today = fields.Date.today()
        for rec in self:
            rec.is_late = bool(
                rec.state == 'planned' and rec.planned_date
                and rec.planned_date.date() < today)

    @api.model
    def _search_is_late(self, operator, value):
        today = fields.Date.today()
        late_domain = [('state', '=', 'planned'),
                       ('planned_date', '<', today)]
        truthy = value in (True, 1, '1', 'true', 'True')
        if operator in ('=', 'in') and truthy:
            return late_domain
        if operator == '=' and not truthy:
            return ['!'] + late_domain
        if operator == '!=':
            return (['!'] + late_domain) if truthy else late_domain
        return late_domain if truthy else ['!'] + late_domain

    # --------------------------------------------------------------- buttons
    def action_confirm_delivery(self):
        for rec in self:
            if rec.state != 'planned':
                raise ValidationError(_(
                    'Only a planned delivery can be confirmed.'))
            if rec.contract_id.state != 'active':
                raise ValidationError(_(
                    'Delivery %s cannot be confirmed: contract %s is not '
                    'active.', rec.name, rec.contract_id.name))
            if not rec.line_ids:
                raise ValidationError(_(
                    'Delivery %s has no equipment line.', rec.name))
            seen = set()
            for line in rec.line_ids:
                equipment = line.equipment_id
                if equipment.id in seen:
                    raise ValidationError(_(
                        'Equipment %s appears twice on delivery %s.',
                        equipment.serial_number, rec.name))
                seen.add(equipment.id)
                if equipment.status != 'available':
                    raise ValidationError(_(
                        'Equipment %s is not available (current status: '
                        '%s).', equipment.serial_number,
                        dict(equipment._fields['status'].selection).get(
                            equipment.status, equipment.status)))
                if line.contract_line_id:
                    other_deliveries = self.env['mob.delivery.line'].\
                        search([
                            ('contract_line_id', '=',
                             line.contract_line_id.id),
                            ('delivery_id.state', '=', 'delivered'),
                            ('delivery_id', '!=', rec.id),
                        ])
                    if other_deliveries:
                        raise ValidationError(_(
                            'Contract line for equipment %s was already '
                            'delivered once: create a new contract line '
                            'for a new rental episode.',
                            equipment.serial_number))
            now = rec.actual_date or fields.Datetime.now()
            rec.write({'state': 'delivered', 'actual_date': now})
            for line in rec.line_ids:
                line.equipment_id._apply_status(
                    'at_customer',
                    partner=rec.contract_id.partner_id,
                    contract=rec.contract_id,
                    rental_start_date=now.date())
                line.equipment_id.message_post(body=_(
                    'Delivered — %s — %s') % (
                        rec.name, rec.contract_id.partner_id.name or '-'))
            rec.message_post(body=_('Delivery confirmed.'))
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state == 'delivered':
                raise ValidationError(_(
                    'A delivered delivery cannot be cancelled: return '
                    'the equipment with a return document.'))
            if rec.state != 'planned':
                raise ValidationError(_(
                    'Only a planned delivery can be cancelled.'))
            rec.state = 'cancelled'
            rec.message_post(body=_('Delivery cancelled.'))
        return True

    # ----------------------------------------------------------- cron C2
    @api.model
    def cron_alert_late_deliveries(self, today=None):
        today = today or fields.Date.today()
        day_start = datetime.combine(today, time.min)
        candidates = self.search([
            ('state', '=', 'planned'),
            ('planned_date', '<', fields.Datetime.to_string(day_start)),
        ]).filtered(lambda r: r.late_alert_sent_date != today)
        for rec in candidates:
            serials = ', '.join(sorted(
                rec.line_ids.equipment_id.mapped('serial_number')))
            subject = _('Late delivery %s — %s') % (
                rec.name, rec.partner_id.name or '')
            body = _(
                'Delivery %s planned on %s for %s is still pending. '
                'Equipment: %s.'
            ) % (rec.name,
                 fields.Datetime.to_string(rec.planned_date),
                 rec.partner_id.name or '-', serials or '-')
            _mob_notify(self.env, rec,
                        rec.technician_id.email if rec.technician_id
                        else False,
                        rec.company_id.email or False, subject, body)
            rec.write({'late_alert_sent_date': today})
        return True


class MobDeliveryLine(models.Model):
    _name = 'mob.delivery.line'
    _description = 'Mobility Delivery Line'
    _order = 'id'

    delivery_id = fields.Many2one(
        'mob.delivery', required=True, ondelete='cascade', index=True)
    equipment_id = fields.Many2one(
        'mob.equipment', required=True, ondelete='restrict', index=True)
    contract_line_id = fields.Many2one(
        'mob.contract.line', ondelete='restrict', index=True)
    category = fields.Selection(
        EQUIPMENT_CATEGORIES, related='equipment_id.category', store=True)
    serial_number = fields.Char(
        related='equipment_id.serial_number', store=True)
    brand_model = fields.Char(
        related='equipment_id.brand_model', store=True)
    condition_notes = fields.Char()
    company_id = fields.Many2one(
        'res.company', related='delivery_id.company_id', store=True,
        index=True)

    _sql_constraints = [
        ('mob_delivery_line_equipment_unique',
         'UNIQUE(delivery_id, equipment_id)',
         'This equipment is already on the delivery.'),
    ]

    @api.constrains('equipment_id', 'delivery_id', 'contract_line_id')
    def _check_line(self):
        """Python mirror of UNIQUE(delivery_id, equipment_id) plus
        company / contract coherence (SQL ignored in Odoo 19/20)."""
        for rec in self:
            if rec.equipment_id.company_id != rec.delivery_id.company_id:
                raise ValidationError(_(
                    'Equipment %s belongs to another company than '
                    'delivery %s.',
                    rec.equipment_id.serial_number, rec.delivery_id.name))
            if rec.contract_line_id:
                if rec.contract_line_id.contract_id != \
                        rec.delivery_id.contract_id:
                    raise ValidationError(_(
                        'Contract line of equipment %s does not belong '
                        'to contract of delivery %s.',
                        rec.equipment_id.serial_number,
                        rec.delivery_id.name))
                if rec.contract_line_id.equipment_id != rec.equipment_id:
                    raise ValidationError(_(
                        'Contract line equipment %s does not match '
                        'delivery line equipment %s.',
                        rec.contract_line_id.equipment_id.serial_number,
                        rec.equipment_id.serial_number))
            duplicates = self.search([
                ('delivery_id', '=', rec.delivery_id.id),
                ('equipment_id', '=', rec.equipment_id.id),
                ('id', '!=', rec.id),
            ])
            if duplicates:
                raise ValidationError(_(
                    'Equipment %s appears twice on delivery %s.',
                    rec.equipment_id.serial_number, rec.delivery_id.name))

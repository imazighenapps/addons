# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .mob_equipment import EQUIPMENT_CATEGORIES

RETURN_CONDITIONS = [
    ('complete', 'Complete'),
    ('dirty', 'Complete but soiled'),
    ('damaged', 'Damaged'),
]


class MobReturn(models.Model):
    _name = 'mob.return'
    _description = 'Mobility Equipment Return'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'return_date desc, id desc'

    name = fields.Char(readonly=True)
    contract_id = fields.Many2one(
        'mob.contract', required=True, ondelete='restrict', index=True)
    partner_id = fields.Many2one(
        'res.partner', related='contract_id.partner_id', store=True)
    technician_id = fields.Many2one(
        'res.users', required=True, default=lambda self: self.env.user)
    return_date = fields.Date(
        required=True, default=fields.Date.today, index=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('cancelled', 'Cancelled'),
    ], required=True, default='draft', index=True)
    signature_collected = fields.Boolean(default=False)
    line_ids = fields.One2many('mob.return.line', 'return_id')
    equipment_count = fields.Integer(
        compute='_compute_equipment_count', store=True)
    decontamination_count = fields.Integer(
        compute='_compute_decontamination_count', store=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        ondelete='restrict', index=True)
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'mob.return') or _('New')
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

    @api.depends('line_ids.decontamination_required')
    def _compute_decontamination_count(self):
        for rec in self:
            rec.decontamination_count = len(rec.line_ids.filtered(
                lambda l: l.decontamination_required))

    # --------------------------------------------------------------- buttons
    def action_confirm_return(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError(_(
                    'Only a draft return can be confirmed.'))
            if not rec.line_ids:
                raise ValidationError(_(
                    'Return %s has no equipment line.', rec.name))
            if rec.contract_id.state == 'cancelled':
                raise ValidationError(_(
                    'Return %s cannot be confirmed: contract %s is '
                    'cancelled.', rec.name, rec.contract_id.name))
            seen = set()
            for line in rec.line_ids:
                equipment = line.equipment_id
                if equipment.id in seen:
                    raise ValidationError(_(
                        'Equipment %s appears twice on return %s.',
                        equipment.serial_number, rec.name))
                seen.add(equipment.id)
                if equipment.status != 'at_customer':
                    raise ValidationError(_(
                        'Equipment %s is not at a customer (current '
                        'status: %s): it cannot be returned.',
                        equipment.serial_number,
                        dict(equipment._fields['status'].selection).get(
                            equipment.status, equipment.status)))
            rec.write({'state': 'confirmed'})
            for line in rec.line_ids:
                equipment = line.equipment_id
                if line.decontamination_required:
                    equipment._apply_status('decontamination')
                else:
                    equipment._apply_status('available')
                equipment.message_post(body=_(
                    'Returned — %s — decontamination required: %s') % (
                        dict(RETURN_CONDITIONS).get(line.condition,
                                                    line.condition),
                        _('yes') if line.decontamination_required
                        else _('no')))
            rec.message_post(body=_('Return confirmed.'))
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError(_(
                    'Only a draft return can be cancelled.'))
            rec.state = 'cancelled'
            rec.message_post(body=_('Return cancelled.'))
        return True

    def action_create_decontamination(self):
        """Create a draft decontamination certificate pre-filled with the
        lines requiring decontamination, and open it (spec 5.6)."""
        self.ensure_one()
        if self.state != 'confirmed':
            raise ValidationError(_(
                'A decontamination certificate can only be created '
                'from a confirmed return.'))
        required_lines = self.line_ids.filtered(
            lambda l: l.decontamination_required)
        decon = self.env['mob.decontamination'].create({
            'return_id': self.id,
            'decontamination_date': fields.Date.today(),
            'line_ids': [fields.Command.create({
                'equipment_id': line.equipment_id.id,
                'return_line_id': line.id,
                'result': 'passed',
            }) for line in required_lines],
        })
        self.message_post(body=_(
            'Decontamination certificate %s created.') % decon.name)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Decontamination Certificate'),
            'res_model': 'mob.decontamination',
            'view_mode': 'form',
            'res_id': decon.id,
            'target': 'current',
        }


class MobReturnLine(models.Model):
    _name = 'mob.return.line'
    _description = 'Mobility Return Line'
    _order = 'id'

    return_id = fields.Many2one(
        'mob.return', required=True, ondelete='cascade', index=True)
    equipment_id = fields.Many2one(
        'mob.equipment', required=True, ondelete='restrict', index=True)
    contract_line_id = fields.Many2one(
        'mob.contract.line', ondelete='restrict', index=True)
    category = fields.Selection(
        EQUIPMENT_CATEGORIES, related='equipment_id.category', store=True)
    serial_number = fields.Char(
        related='equipment_id.serial_number', store=True)
    condition = fields.Selection(
        RETURN_CONDITIONS, required=True, default='complete')
    decontamination_required = fields.Boolean(required=True, default=True)
    condition_notes = fields.Char()
    company_id = fields.Many2one(
        'res.company', related='return_id.company_id', store=True,
        index=True)

    _sql_constraints = [
        ('mob_return_line_equipment_unique',
         'UNIQUE(return_id, equipment_id)',
         'This equipment is already on the return.'),
    ]

    @api.constrains('equipment_id', 'return_id', 'contract_line_id')
    def _check_line(self):
        """Python mirror of UNIQUE(return_id, equipment_id) plus
        company / contract coherence (SQL ignored in Odoo 19/20)."""
        for rec in self:
            if rec.equipment_id.company_id != rec.return_id.company_id:
                raise ValidationError(_(
                    'Equipment %s belongs to another company than '
                    'return %s.',
                    rec.equipment_id.serial_number, rec.return_id.name))
            if rec.contract_line_id:
                if rec.contract_line_id.contract_id != \
                        rec.return_id.contract_id:
                    raise ValidationError(_(
                        'Contract line of equipment %s does not belong '
                        'to contract of return %s.',
                        rec.equipment_id.serial_number, rec.return_id.name))
                if rec.contract_line_id.equipment_id != rec.equipment_id:
                    raise ValidationError(_(
                        'Contract line equipment %s does not match '
                        'return line equipment %s.',
                        rec.contract_line_id.equipment_id.serial_number,
                        rec.equipment_id.serial_number))
            duplicates = self.search([
                ('return_id', '=', rec.return_id.id),
                ('equipment_id', '=', rec.equipment_id.id),
                ('id', '!=', rec.id),
            ])
            if duplicates:
                raise ValidationError(_(
                    'Equipment %s appears twice on return %s.',
                    rec.equipment_id.serial_number, rec.return_id.name))

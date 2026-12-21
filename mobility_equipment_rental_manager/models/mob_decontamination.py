# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .mob_equipment import EQUIPMENT_CATEGORIES

DECONTAMINATION_RESULTS = [
    ('passed', 'Passed'),
    ('failed', 'Failed'),
]


class MobDecontamination(models.Model):
    _name = 'mob.decontamination'
    _description = 'Mobility Equipment Decontamination Certificate'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'decontamination_date desc, id desc'

    name = fields.Char(readonly=True)
    return_id = fields.Many2one(
        'mob.return', ondelete='set null', index=True)
    partner_id = fields.Many2one(
        'res.partner', related='return_id.partner_id', store=True)
    decontamination_date = fields.Date(
        required=True, default=fields.Date.today, index=True)
    method = fields.Text(
        help='Decontamination method actually applied (product, process). '
             'Required at certification, free text in draft.')
    operator_id = fields.Many2one(
        'res.users', required=True, default=lambda self: self.env.user)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('certified', 'Certified'),
        ('cancelled', 'Cancelled'),
    ], required=True, default='draft', index=True)
    certified_at = fields.Datetime(readonly=True)
    line_ids = fields.One2many('mob.decontamination.line',
                               'decontamination_id')
    equipment_count = fields.Integer(
        compute='_compute_equipment_count', store=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        ondelete='restrict', index=True)
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'mob.decontamination') or _('New')
        return super().create(vals_list)

    @api.depends('line_ids')
    def _compute_equipment_count(self):
        for rec in self:
            rec.equipment_count = len(rec.line_ids)

    def write(self, vals):
        if any(rec.state == 'certified' for rec in self):
            raise ValidationError(_(
                'A certified decontamination certificate is immutable.'))
        return super().write(vals)

    def unlink(self):
        if any(rec.state == 'certified' for rec in self):
            raise ValidationError(_(
                'A certified decontamination certificate cannot be '
                'deleted.'))
        return super().unlink()

    # --------------------------------------------------------------- buttons
    def action_certify(self):
        today = fields.Date.today()
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError(_(
                    'Only a draft certificate can be certified.'))
            if not rec.line_ids:
                raise ValidationError(_(
                    'Certificate %s has no equipment line.', rec.name))
            if not (rec.method or '').strip():
                raise ValidationError(_(
                    'Certificate %s: describe the decontamination '
                    'method before certifying.', rec.name))
            if rec.decontamination_date and \
                    rec.decontamination_date > today:
                raise ValidationError(_(
                    'Certificate %s: the decontamination date cannot be '
                    'in the future.', rec.name))
            for line in rec.line_ids:
                equipment = line.equipment_id
                if equipment.status != 'decontamination':
                    raise ValidationError(_(
                        'Equipment %s is not in decontamination '
                        '(current status: %s).',
                        equipment.serial_number,
                        dict(equipment._fields['status'].selection).get(
                            equipment.status, equipment.status)))
                if line.result != 'passed':
                    raise ValidationError(_(
                        'Equipment %s failed decontamination: clean it '
                        'again and set the line result to Passed before '
                        'certifying.', equipment.serial_number))
            rec.write({
                'state': 'certified',
                'certified_at': fields.Datetime.now(),
            })
            for line in rec.line_ids:
                line.equipment_id._apply_status('available')
                line.equipment_id.message_post(body=_(
                    'Decontaminated — %s — %s') % (
                        rec.name, (rec.method or '').strip()))
            rec.message_post(body=_('Certificate certified.'))
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state == 'certified':
                raise ValidationError(_(
                    'A certified certificate cannot be cancelled: create '
                    'a new certificate if needed.'))
            if rec.state != 'draft':
                raise ValidationError(_(
                    'Only a draft certificate can be cancelled.'))
            rec.state = 'cancelled'
            rec.message_post(body=_('Certificate cancelled.'))
        return True


class MobDecontaminationLine(models.Model):
    _name = 'mob.decontamination.line'
    _description = 'Mobility Decontamination Line'
    _order = 'id'

    decontamination_id = fields.Many2one(
        'mob.decontamination', required=True, ondelete='cascade',
        index=True)
    equipment_id = fields.Many2one(
        'mob.equipment', required=True, ondelete='restrict', index=True)
    return_line_id = fields.Many2one(
        'mob.return.line', ondelete='restrict', index=True)
    category = fields.Selection(
        EQUIPMENT_CATEGORIES, related='equipment_id.category', store=True)
    serial_number = fields.Char(
        related='equipment_id.serial_number', store=True)
    result = fields.Selection(
        DECONTAMINATION_RESULTS, required=True, default='passed')
    notes = fields.Char()
    company_id = fields.Many2one(
        'res.company', related='decontamination_id.company_id',
        store=True, index=True)

    _sql_constraints = [
        ('mob_decontamination_line_equipment_unique',
         'UNIQUE(decontamination_id, equipment_id)',
         'This equipment is already on the certificate.'),
    ]

    @api.constrains('equipment_id', 'decontamination_id')
    def _check_line(self):
        """Python mirror of UNIQUE(decontamination_id, equipment_id)
        plus company coherence (SQL ignored in Odoo 19/20)."""
        for rec in self:
            if rec.equipment_id.company_id != \
                    rec.decontamination_id.company_id:
                raise ValidationError(_(
                    'Equipment %s belongs to another company than '
                    'certificate %s.',
                    rec.equipment_id.serial_number,
                    rec.decontamination_id.name))
            duplicates = self.search([
                ('decontamination_id', '=', rec.decontamination_id.id),
                ('equipment_id', '=', rec.equipment_id.id),
                ('id', '!=', rec.id),
            ])
            if duplicates:
                raise ValidationError(_(
                    'Equipment %s appears twice on certificate %s.',
                    rec.equipment_id.serial_number,
                    rec.decontamination_id.name))

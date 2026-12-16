# -*- coding: utf-8 -*-
"""Repair order zone: exactly one zone per type per order (spec 5.6)."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

ZONE_TYPE_SELECTION = [
    ('engine', 'Engine'),
    ('habitation', 'Habitation'),
    ('accessories', 'Accessories'),
]

class MotorhomeRepairZone(models.Model):
    _name = 'motorhome.repair.zone'
    _description = 'Motorhome Repair Zone'
    _order = 'order_id, sequence, id'

    order_id = fields.Many2one(
        comodel_name='motorhome.repair.order', string='Repair Order',
        required=True, ondelete='cascade', check_company=True)
    sequence = fields.Integer(string='Sequence', required=True, default=10)
    zone_type = fields.Selection(
        selection=ZONE_TYPE_SELECTION, string='Zone Type', required=True)
    is_open = fields.Boolean(string='Open', required=True, default=True)
    checklist_template_id = fields.Many2one(
        comodel_name='motorhome.checklist.template',
        string='Checklist Template', ondelete='set null',
        check_company=True)
    result_line_ids = fields.One2many(
        comodel_name='motorhome.repair.checklist.line',
        inverse_name='zone_id', string='Checklist Results')
    checklist_completed = fields.Boolean(
        string='Checklist Completed', required=True, default=False,
        compute='_compute_checklist_completed', store=True)

    _repair_zone_order_type_unique = models.Constraint(
        'unique(order_id, zone_type)',
        'This zone already exists on the order.',
    )

    @api.depends('result_line_ids', 'result_line_ids.result',
                 'result_line_ids.is_required')
    def _compute_checklist_completed(self):
        for zone in self:
            lines = zone.result_line_ids
            zone.checklist_completed = bool(lines) and all(
                line.result for line in lines if line.is_required)

    # ------------------------------------------------------------------
    # Uniqueness (order_id, zone_type) + template scope guard (spec 6.2)
    # ------------------------------------------------------------------
    def _check_zone_vals(self, vals_list, exclude_ids=()):
        seen = set()
        for vals in vals_list:
            order_id = vals.get('order_id')
            zone_type = vals.get('zone_type')
            if not order_id or not zone_type:
                continue
            key = (order_id, zone_type)
            if key in seen:
                raise ValidationError(_(
                    'This zone already exists on the order.'))
            seen.add(key)
            existing = self.env['motorhome.repair.zone'].search([
                ('order_id', '=', order_id),
                ('zone_type', '=', zone_type),
                ('id', 'not in', list(exclude_ids)),
            ], limit=1)
            if existing:
                raise ValidationError(_(
                    'This zone already exists on the order.'))
            template_id = vals.get('checklist_template_id')
            if template_id:
                template = self.env['motorhome.checklist.template'].browse(
                    template_id)
                if template.scope != zone_type:
                    raise ValidationError(_(
                        'The checklist template scope must match the '
                        'zone type (%s).', zone_type))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_zone_vals(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if 'order_id' in vals or 'zone_type' in vals or \
                'checklist_template_id' in vals:
            if len(self) > 1 and ('zone_type' in vals or
                                  'order_id' in vals):
                raise ValidationError(_(
                    'This zone already exists on the order.'))
            effective_list = []
            for record in self:
                effective_list.append({
                    'order_id': vals.get('order_id', record.order_id.id),
                    'zone_type': vals.get('zone_type', record.zone_type),
                    'checklist_template_id': vals.get(
                        'checklist_template_id',
                        record.checklist_template_id.id),
                })
            self._check_zone_vals(effective_list, exclude_ids=self.ids)
        return super().write(vals)

    @api.constrains('order_id', 'zone_type', 'checklist_template_id')
    def _constrains_zone_rules(self):
        for record in self:
            duplicate = self.env['motorhome.repair.zone'].search([
                ('order_id', '=', record.order_id.id),
                ('zone_type', '=', record.zone_type),
                ('id', '!=', record.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'This zone already exists on the order.'))
            template = record.checklist_template_id
            if template and template.scope != record.zone_type:
                raise ValidationError(_(
                    'The checklist template scope must match the zone '
                    'type (%s).', record.zone_type))

    def action_generate_from_template(self):
        """Copy template items as empty results (spec 9.3). Never
        overwrites workshop input: refuses when results already exist."""
        self.ensure_one()
        template = self.checklist_template_id
        if not template:
            raise ValidationError(_(
                'Select a checklist template for this zone first.'))
        if template.scope != self.zone_type:
            raise ValidationError(_(
                'The checklist template scope must match the zone type '
                '(%s).', self.zone_type))
        if self.result_line_ids:
            raise ValidationError(_(
                'Checklist results already exist: delete them first '
                'before generating from the template.'))
        lines_vals = [{
            'zone_id': self.id,
            'sequence': item.sequence,
            'item_name': item.name,
            'is_required': item.is_required,
            'result': False,
        } for item in template.item_ids.sorted(
            key=lambda item: (item.sequence, item.id))]
        if lines_vals:
            self.env['motorhome.repair.checklist.line'].create(lines_vals)
        return True

class MotorhomeRepairChecklistLine(models.Model):
    _name = 'motorhome.repair.checklist.line'
    _description = 'Motorhome Repair Checklist Result'
    _order = 'zone_id, sequence, id'

    zone_id = fields.Many2one(
        comodel_name='motorhome.repair.zone', string='Zone',
        required=True, ondelete='cascade', check_company=True)
    sequence = fields.Integer(string='Sequence', required=True, default=10)
    item_name = fields.Char(string='Item', required=True)
    is_required = fields.Boolean(string='Required', required=True,
                                 default=True)
    result = fields.Selection(
        selection=[
            ('ok', 'OK'),
            ('ko', 'KO'),
            ('na', 'N/A'),
        ], string='Result')
    note = fields.Char(string='Note')

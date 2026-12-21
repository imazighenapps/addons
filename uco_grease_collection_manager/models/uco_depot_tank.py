# -*- coding: utf-8 -*-
"""Cuves dépôt — ``uco.depot.tank``.

Stock courant = Σ entrées − Σ sorties du grand livre des mouvements
(compute stocké, directement filtrable/triable).
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .uco_utils import check_access_guard, check_code_uniqueness


class UcoDepotTank(models.Model):
    _name = 'uco.depot.tank'
    _description = 'Cuve dépôt'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'code, id'
    _check_company_auto = True

    name = fields.Char(
        string='Référence', required=True, default=False, copy=False,
        readonly=True, index=True)
    code = fields.Char(
        string='Code cuve', required=True, index=True, tracking=True,
        help='Code unique par société (enregistré en majuscules).')
    company_id = fields.Many2one(
        'res.company', string='Société', required=True,
        default=lambda self: self.env.company, index=True,
        ondelete='restrict')
    capacity_litres = fields.Float(
        string='Capacité (L)', required=True, digits=(16, 2))
    current_stock_litres = fields.Float(
        string='Stock courant (L)', compute='_compute_current_stock',
        store=True, digits=(16, 2),
        help='Σ des entrées − Σ des sorties du grand livre de la cuve.')
    movement_ids = fields.One2many(
        'uco.depot.movement', 'tank_id', string='Mouvements')
    location = fields.Char(string='Emplacement au dépôt')
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Notes')

    _sql_constraints = [
        ('uco_depot_tank_code_company_unique',
         'UNIQUE(code, company_id)',
         'Ce code de cuve existe déjà pour cette société.'),
        ('uco_depot_tank_capacity_check', 'CHECK(capacity_litres > 0)',
         'La capacité de la cuve doit être supérieure à 0 litre.'),
    ]

    @api.depends('movement_ids.movement_type',
                 'movement_ids.quantity_litres')
    def _compute_current_stock(self):
        for tank in self:
            stock = 0.0
            for movement in tank.movement_ids:
                if movement.movement_type == 'in':
                    stock += movement.quantity_litres or 0.0
                elif movement.movement_type == 'out':
                    stock -= movement.quantity_litres or 0.0
            tank.current_stock_litres = stock

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'uco.depot.tank')
            capacity = vals.get('capacity_litres')
            if capacity is not None and capacity <= 0:
                raise ValidationError(_(
                    'La capacité de la cuve « %(code)s » doit être '
                    'supérieure à 0 litre.',
                    code=vals.get('code') or _('nouvelle cuve')))
        check_code_uniqueness(self.env, 'uco.depot.tank', 'code',
                              vals_list)
        return super().create(vals_list)

    def write(self, vals):
        capacity = vals.get('capacity_litres')
        if capacity is not None and capacity <= 0:
            raise ValidationError(_(
                'La capacité de la cuve doit rester supérieure à 0 '
                'litre.'))
        if vals.get('code') is not None:
            probe = dict(vals)
            probe.setdefault('company_id', self[:1].company_id.id
                             if self else self.env.company.id)
            check_code_uniqueness(
                self.env, 'uco.depot.tank', 'code', [probe],
                exclude_ids=self.ids)
            vals['code'] = probe['code']
        return super().write(vals)

    @api.constrains('capacity_litres')
    def _constrains_capacity(self):
        for tank in self:
            if tank.capacity_litres <= 0:
                raise ValidationError(_(
                    'La capacité de la cuve « %(code)s » doit être '
                    'supérieure à 0 litre.', code=tank.code))

    def unlink(self):
        check_access_guard(self, 'unlink')
        for tank in self:
            if tank.movement_ids:
                raise ValidationError(_(
                    'La cuve « %(code)s » a des mouvements : elle ne '
                    'peut pas être supprimée.', code=tank.code))
        return super().unlink()

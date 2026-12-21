# -*- coding: utf-8 -*-
"""Mouvements de cuve — ``uco.depot.movement`` (grand livre).

Entrées créées par la validation d'enlèvement, sorties par la
confirmation de vente raffineur. Création directe possible, mais le
gate anti-survente s'applique aussi en ``create()`` sur le lot.
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .uco_utils import check_access_guard, inherit_company_id


class UcoDepotMovement(models.Model):
    _name = 'uco.depot.movement'
    _description = 'Mouvement de cuve'
    _order = 'movement_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Référence', required=True, default=False, copy=False,
        readonly=True, index=True)
    tank_id = fields.Many2one(
        'uco.depot.tank', string='Cuve', required=True,
        ondelete='restrict', check_company=True, index=True)
    company_id = fields.Many2one(
        'res.company', string='Société', related='tank_id.company_id',
        store=True, readonly=True, index=True)
    movement_type = fields.Selection([
        ('in', 'Entrée'),
        ('out', 'Sortie'),
    ], string='Type', required=True)
    quantity_litres = fields.Float(
        string='Quantité (L)', required=True, digits=(16, 2),
        help='Valeur absolue : le signe vient du type de mouvement.')
    movement_date = fields.Datetime(
        string='Date du mouvement', required=True,
        default=lambda self: fields.Datetime.now())
    partner_id = fields.Many2one(
        'res.partner', string='Partenaire', ondelete='set null',
        check_company=True)
    pickup_id = fields.Many2one(
        'uco.pickup', string='Enlèvement d\'origine',
        ondelete='restrict', check_company=True)
    refiner_sale_id = fields.Many2one(
        'uco.refiner.sale', string='Vente raffineur',
        ondelete='restrict', check_company=True)
    move_id = fields.Many2one(
        'account.move', string='Brouillon lié', ondelete='set null',
        readonly=True)
    description = fields.Char(string='Libellé')

    _sql_constraints = [
        ('uco_depot_movement_qty_check', 'CHECK(quantity_litres > 0)',
         'La quantité d\'un mouvement doit être supérieure à 0 litre.'),
    ]

    def _stock_by_tank(self, tank_ids, exclude_ids=()):
        """Stock lu en base (Σ entrées − Σ sorties existantes)."""
        if not tank_ids:
            return {}
        domain = [('tank_id', 'in', sorted(tank_ids))]
        if exclude_ids:
            domain.append(('id', 'not in', list(exclude_ids)))
        existing = self.with_context(active_test=False).search(domain)
        stock = {tank_id: 0.0 for tank_id in tank_ids}
        for movement in existing:
            if movement.movement_type == 'in':
                stock[movement.tank_id.id] += (
                    movement.quantity_litres or 0.0)
            elif movement.movement_type == 'out':
                stock[movement.tank_id.id] -= (
                    movement.quantity_litres or 0.0)
        return stock

    def _pre_values(self, vals):
        quantity = vals.get('quantity_litres')
        if quantity is not None and quantity <= 0:
            raise ValidationError(_(
                'La quantité du mouvement doit être supérieure à 0 '
                'litre (reçu: %(qty)s).', qty=quantity))
        if vals.get('movement_type') == 'in' \
                and not vals.get('pickup_id'):
            raise ValidationError(_(
                'Un mouvement d\'entrée exige un enlèvement '
                'd\'origine (pickup_id manquant).'))
        if vals.get('movement_type') == 'out' \
                and not vals.get('refiner_sale_id'):
            raise ValidationError(_(
                'Un mouvement de sortie exige une vente raffineur '
                '(refiner_sale_id manquant).'))

    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(
            self.env, vals_list, 'tank_id', 'uco.depot.tank')
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'uco.depot.movement')
            self._pre_values(vals)
        # Anti-survente (§6.9.6) : sorties du lot comparées au stock
        # calculé depuis la base, AVANT insertion de quoi que ce soit.
        out_by_tank = {}
        for vals in vals_list:
            if vals.get('movement_type') == 'out':
                out_by_tank[vals.get('tank_id')] = (
                    out_by_tank.get(vals.get('tank_id'), 0.0)
                    + (vals.get('quantity_litres') or 0.0))
        if out_by_tank:
            stock_by_tank = self._stock_by_tank(set(out_by_tank))
            tanks = self.env['uco.depot.tank'].browse(
                sorted(out_by_tank))
            tank_by_id = {tank.id: tank for tank in tanks}
            for tank_id, out_qty in out_by_tank.items():
                stock = stock_by_tank.get(tank_id, 0.0)
                if out_qty > stock:
                    tank = tank_by_id.get(tank_id)
                    raise ValidationError(_(
                        'Sortie de cuve refusée : %(out)s L demandés '
                        'pour la cuve « %(tank)s » alors que le stock '
                        'en base est de %(stock)s L (anti-survente).',
                        out=out_qty,
                        tank=(tank.code or tank.name) if tank
                        else tank_id,
                        stock=stock))
        return super().create(vals_list)

    def write(self, vals):
        quantity = vals.get('quantity_litres')
        if quantity is not None and quantity <= 0:
            raise ValidationError(_(
                'La quantité du mouvement doit rester supérieure à 0 '
                'litre.'))
        if {'tank_id', 'movement_type', 'quantity_litres'} & set(vals):
            # Même gate à l'écriture : une sortie réécrite ne peut pas
            # dépasser le stock de sa cuve (hors elle-même).
            for movement in self:
                new_type = vals.get('movement_type',
                                     movement.movement_type)
                new_tank = vals.get('tank_id', movement.tank_id.id)
                new_qty = vals.get('quantity_litres',
                                   movement.quantity_litres)
                if new_type == 'out':
                    stock = self._stock_by_tank(
                        {new_tank}, exclude_ids=[movement.id]
                    ).get(new_tank, 0.0)
                    if (new_qty or 0.0) > stock:
                        raise ValidationError(_(
                            'Sortie de cuve refusée à l\'écriture : '
                            '%(out)s L demandés pour la cuve '
                            '« %(tank)s » alors que le stock hors ce '
                            'mouvement est de %(stock)s L.',
                            out=new_qty,
                            tank=movement.tank_id.code or new_tank,
                            stock=stock))
        return super().write(vals)

    @api.constrains('movement_type', 'pickup_id', 'refiner_sale_id',
                    'quantity_litres', 'tank_id', 'company_id')
    def _constrains_movement(self):
        for movement in self:
            if movement.quantity_litres <= 0:
                raise ValidationError(_(
                    'La quantité du mouvement « %(name)s » doit être '
                    'supérieure à 0 litre.', name=movement.name))
            if movement.movement_type == 'in' and not movement.pickup_id:
                raise ValidationError(_(
                    'Le mouvement d\'entrée « %(name)s » exige un '
                    'enlèvement d\'origine.', name=movement.name))
            if movement.movement_type == 'out' \
                    and not movement.refiner_sale_id:
                raise ValidationError(_(
                    'Le mouvement de sortie « %(name)s » exige une '
                    'vente raffineur liée.', name=movement.name))
            if (movement.company_id and movement.tank_id.company_id
                    and movement.company_id
                    != movement.tank_id.company_id):
                raise ValidationError(_(
                    'Le mouvement « %(name)s » n\'appartient pas à la '
                    'société de sa cuve.', name=movement.name))

    def unlink(self):
        check_access_guard(self, 'unlink')
        return super().unlink()

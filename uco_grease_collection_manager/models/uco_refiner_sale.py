# -*- coding: utf-8 -*-
"""Ventes raffineur — ``uco.refiner.sale``.

Gate anti-survente à la confirmation (quantité ≤ stock de cuve) ;
brouillon de facture ``out_invoice`` créé sur bouton, jamais posté.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .uco_utils import (
    check_access_guard,
    get_journal,
    get_product_account,
    require_manager,
)

PRICE_DIGITS = (16, 4)
LOCKED_SALE_FIELDS = {'tank_id', 'quantity_litres', 'price_per_litre'}


class UcoRefinerSale(models.Model):
    _name = 'uco.refiner.sale'
    _description = 'Vente d\'huile au raffineur'
    _order = 'sale_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Référence', required=True, default=False, copy=False,
        readonly=True, index=True)
    partner_id = fields.Many2one(
        'res.partner', string='Raffineur', required=True,
        ondelete='restrict', check_company=True, tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True,
        default=lambda self: self.env.company, index=True,
        ondelete='restrict')
    tank_id = fields.Many2one(
        'uco.depot.tank', string='Cuve source', required=True,
        ondelete='restrict', check_company=True)
    sale_date = fields.Date(
        string='Date de vente', required=True,
        default=lambda self: fields.Date.context_today(self))
    quantity_litres = fields.Float(
        string='Quantité (L)', required=True, digits=(16, 2))
    price_per_litre = fields.Float(
        string='Prix (€/L)', required=True, digits=PRICE_DIGITS,
        help='Saisi manuellement (aucune indexation externe en V1).')
    amount = fields.Float(
        string='Montant (€)', compute='_compute_amount', store=True,
        digits=(16, 2))
    product_id = fields.Many2one(
        'product.product', string='Produit facturé', required=True,
        ondelete='restrict')
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('confirmed', 'Confirmée'),
        ('cancelled', 'Annulée'),
    ], string='État', required=True, default='draft', copy=False,
        tracking=True, index=True)
    movement_id = fields.Many2one(
        'uco.depot.movement', string='Mouvement de sortie',
        ondelete='set null', readonly=True, copy=False)
    invoice_id = fields.Many2one(
        'account.move', string='Brouillon de facture',
        ondelete='set null', readonly=True, copy=False)
    notes = fields.Text(string='Notes')

    _sql_constraints = [
        ('uco_refiner_sale_qty_check',
         'CHECK(quantity_litres > 0 AND price_per_litre > 0)',
         'La quantité et le prix d\'une vente raffineur doivent être '
         'supérieurs à 0.'),
    ]

    @api.depends('quantity_litres', 'price_per_litre')
    def _compute_amount(self):
        for sale in self:
            sale.amount = (
                (sale.quantity_litres or 0.0)
                * (sale.price_per_litre or 0.0))

    def _pre_values(self, vals):
        quantity = vals.get('quantity_litres')
        if quantity is not None and quantity <= 0:
            raise ValidationError(_(
                'La quantité de la vente doit être supérieure à 0 '
                'litre (reçu: %(qty)s).', qty=quantity))
        price = vals.get('price_per_litre')
        if price is not None and price <= 0:
            raise ValidationError(_(
                'Le prix au litre de la vente doit être supérieur à 0 '
                '(reçu: %(price)s).', price=price))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'uco.refiner.sale')
            self._pre_values(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._pre_values(vals)
        offending = LOCKED_SALE_FIELDS.intersection(vals)
        if offending:
            for sale in self:
                if sale.state in ('confirmed', 'cancelled'):
                    raise ValidationError(_(
                        'La vente « %(name)s » est %(state)s : les '
                        'champs %(fields)s sont verrouillés.',
                        name=sale.name, state=sale.state,
                        fields=', '.join(sorted(offending))))
        return super().write(vals)

    @api.constrains('quantity_litres', 'price_per_litre')
    def _constrains_sale_values(self):
        for sale in self:
            if sale.quantity_litres <= 0:
                raise ValidationError(_(
                    'La quantité de la vente « %(name)s » doit être '
                    'supérieure à 0 litre.', name=sale.name))
            if sale.price_per_litre <= 0:
                raise ValidationError(_(
                    'Le prix au litre de la vente « %(name)s » doit '
                    'être supérieur à 0.', name=sale.name))

    def unlink(self):
        check_access_guard(self, 'unlink')
        for sale in self:
            if sale.state == 'confirmed' \
                    and (sale.movement_id or sale.invoice_id):
                raise ValidationError(_(
                    'La vente confirmée « %(name)s » a un mouvement '
                    'ou un brouillon lié : suppression impossible.',
                    name=sale.name))
        return super().unlink()

    def _tank_stock_from_ledger(self):
        """Stock de la cuve lu dans le grand livre (Σ in − Σ out)."""
        self.ensure_one()
        movements = self.env['uco.depot.movement'].with_context(
            active_test=False).search([
                ('tank_id', '=', self.tank_id.id)])
        stock = 0.0
        for movement in movements:
            if movement.movement_type == 'in':
                stock += movement.quantity_litres or 0.0
            elif movement.movement_type == 'out':
                stock -= movement.quantity_litres or 0.0
        return stock

    def action_confirm(self):
        require_manager(self.env)
        for sale in self:
            if sale.state != 'draft':
                raise UserError(_(
                    'Seule une vente brouillon peut être confirmée '
                    '(« %(name)s »).', name=sale.name))
            stock = sale._tank_stock_from_ledger()
            if sale.quantity_litres > stock:
                raise UserError(_(
                    'Vente « %(name)s » refusée : %(qty)s L demandés '
                    'alors que la cuve « %(tank)s » ne contient que '
                    '%(stock)s L (vente refusée, la vente reste en '
                    'brouillon).',
                    name=sale.name, qty=sale.quantity_litres,
                    tank=sale.tank_id.code or sale.tank_id.name,
                    stock=stock))
        for sale in self:
            movement = self.env['uco.depot.movement'].create({
                'tank_id': sale.tank_id.id,
                'movement_type': 'out',
                'quantity_litres': sale.quantity_litres,
                'partner_id': sale.partner_id.id,
                'refiner_sale_id': sale.id,
                'description': sale.name,
            })
            sale.write({'state': 'confirmed', 'movement_id': movement.id})
        return True

    def action_create_invoice(self):
        require_manager(self.env)
        for sale in self:
            if sale.state != 'confirmed':
                raise UserError(_(
                    'Seule une vente confirmée peut générer son '
                    'brouillon de facture (« %(name)s »).',
                    name=sale.name))
            if sale.invoice_id:
                continue  # Idempotent : jamais de second brouillon.
            existing = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('ref', '=', sale.name),
                ('partner_id', '=', sale.partner_id.id),
                ('company_id', '=', sale.company_id.id),
            ], limit=1, order='id')
            if existing:
                sale.write({'invoice_id': existing.id})
                continue
            journal = get_journal(self.env, 'sale', sale.company_id)
            if not journal:
                raise UserError(_(
                    'Aucun journal de vente pour la société '
                    '%(company)s : brouillon impossible pour la '
                    'vente « %(name)s ».',
                    company=sale.company_id.name, name=sale.name))
            account = get_product_account(
                self.env, sale.product_id, sale.company_id, 'income')
            if not account:
                raise UserError(_(
                    'Aucun compte de revenu pour le produit '
                    '« %(product)s » (société %(company)s).',
                    product=sale.product_id.display_name,
                    company=sale.company_id.name))
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': sale.partner_id.id,
                'company_id': sale.company_id.id,
                'journal_id': journal.id,
                'invoice_date': sale.sale_date
                or fields.Date.context_today(sale),
                'ref': sale.name,
                'invoice_line_ids': [fields.Command.create({
                    'product_id': sale.product_id.id,
                    'name': sale.product_id.display_name,
                    'quantity': sale.quantity_litres,
                    'price_unit': sale.price_per_litre,
                    'account_id': account.id,
                    'tax_ids': [fields.Command.set([])],
                })],
            })
            sale.write({'invoice_id': move.id})
            if sale.movement_id:
                sale.movement_id.write({'move_id': move.id})
        return True

    def action_cancel(self):
        require_manager(self.env)
        for sale in self:
            if sale.state == 'cancelled':
                raise UserError(_(
                    'La vente « %(name)s » est déjà annulée.',
                    name=sale.name))
            if sale.state == 'confirmed':
                if sale.movement_id:
                    raise UserError(_(
                        'La vente confirmée « %(name)s » a déjà sa '
                        'sortie de cuve (%(movement)s) : annulation '
                        'refusée en V1 — passez par une vente de '
                        'correction manuelle pour rééquilibrer le '
                        'stock.',
                        name=sale.name, movement=sale.movement_id.name))
                if sale.invoice_id:
                    raise UserError(_(
                        'La vente confirmée « %(name)s » a un '
                        'brouillon lié : annulation refusée.',
                        name=sale.name))
        self.write({'state': 'cancelled'})
        return True

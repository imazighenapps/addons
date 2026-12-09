# -*- coding: utf-8 -*-
"""Contrats par site client — ``uco.contract``.

Modes ``buy`` (achat au litre), ``service`` (prestation facturée) et
``mixed`` (les deux) ; fréquence et jour de tournée pour le cron de
génération ; seuil de remplissage informatif.
"""

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .uco_utils import (
    assign_sequences,
    check_access_guard,
    check_code_uniqueness,
    require_manager,
)

PRICE_DIGITS = (16, 4)
WEEKDAY_SELECTION = [
    ('mon', 'Lundi'), ('tue', 'Mardi'), ('wed', 'Mercredi'),
    ('thu', 'Jeudi'), ('fri', 'Vendredi'), ('sat', 'Samedi'),
    ('sun', 'Dimanche'),
]


class UcoContract(models.Model):
    _name = 'uco.contract'
    _description = 'Contrat de collecte d\'huile usagée'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Référence', required=True, default=False, copy=False,
        readonly=True, index=True)
    partner_id = fields.Many2one(
        'res.partner', string='Producteur (site client)', required=True,
        ondelete='restrict', check_company=True, tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True,
        default=lambda self: self.env.company, index=True,
        ondelete='restrict')
    mode = fields.Selection([
        ('buy', 'Achat au litre'),
        ('service', 'Service facturé'),
        ('mixed', 'Mixte (achat + service)'),
    ], string='Mode', required=True, default='buy', tracking=True)
    buy_price_per_litre = fields.Float(
        string='Prix d\'achat (€/L)', default=0.0, digits=PRICE_DIGITS)
    service_price_per_litre = fields.Float(
        string='Prix de service (€/L)', default=0.0, digits=PRICE_DIGITS)
    frequency = fields.Selection([
        ('weekly', 'Hebdomadaire'),
        ('biweekly', 'Toutes les deux semaines'),
        ('monthly', 'Mensuelle'),
    ], string='Fréquence', required=True, default='weekly',
        tracking=True)
    weekday = fields.Selection(
        WEEKDAY_SELECTION, string='Jour de tournée', default='mon')
    day_of_month = fields.Integer(
        string='Jour du mois', default=1)
    filling_threshold_pct = fields.Float(
        string='Seuil de remplissage (%)', default=80.0,
        digits=(16, 2))
    start_date = fields.Date(
        string='Date de début', required=True,
        default=lambda self: fields.Date.context_today(self),
        tracking=True)
    end_date = fields.Date(
        string='Date de fin', required=True, tracking=True)
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('active', 'Actif'),
        ('ended', 'Terminé'),
        ('cancelled', 'Annulé'),
    ], string='État', required=True, default='draft', copy=False,
        tracking=True, index=True)
    driver_id = fields.Many2one(
        'res.users', string='Chauffeur par défaut', ondelete='set null',
        domain="[('active', '=', True)]")
    default_tank_id = fields.Many2one(
        'uco.depot.tank', string='Cuve par défaut', ondelete='set null',
        check_company=True,
        domain="[('company_id', '=', company_id)]")
    purchase_product_id = fields.Many2one(
        'product.product', string='Produit d\'achat (brouillon)',
        ondelete='set null')
    service_product_id = fields.Many2one(
        'product.product', string='Produit de service (brouillon)',
        ondelete='set null')
    container_ids = fields.One2many(
        'uco.container', 'contract_id', string='Contenants posés')
    pickup_ids = fields.One2many(
        'uco.pickup', 'contract_id', string='Enlèvements')
    is_expiring_soon = fields.Boolean(
        string='Échéance ≤ 30 jours', compute='_compute_is_expiring_soon',
        store=True, search='_search_is_expiring_soon',
        help='Contrat actif dont la date de fin est entre aujourd\'hui '
             'et aujourd\'hui + 30 jours inclus.')
    cancellation_reason = fields.Text(string='Motif d\'annulation')
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Notes')

    _sql_constraints = [
        ('uco_contract_name_company_unique', 'UNIQUE(name, company_id)',
         'Cette référence de contrat existe déjà pour cette société.'),
        ('uco_contract_dates_check', 'CHECK(end_date >= start_date)',
         'La date de fin du contrat est antérieure à sa date de début.'),
    ]

    # ------------------------------------------------------------------
    # is_expiring_soon : compute stocké + search= sur domaine direct
    # (aucun search() imbriqué ; '=', '!=' et 'in' normalisés).
    # ------------------------------------------------------------------
    @api.depends('state', 'end_date')
    def _compute_is_expiring_soon(self):
        today = fields.Date.context_today(self)
        horizon = today + timedelta(days=30)
        for contract in self:
            contract.is_expiring_soon = bool(
                contract.state == 'active' and contract.end_date
                and today <= contract.end_date <= horizon)

    def _expiring_domain(self, wanted):
        today = fields.Date.context_today(self)
        horizon = today + timedelta(days=30)
        if wanted:
            return [('state', '=', 'active'),
                    ('end_date', '>=', today),
                    ('end_date', '<=', horizon)]
        return ['|', '|',
                ('state', '!=', 'active'),
                ('end_date', '<', today),
                ('end_date', '>', horizon)]

    def _search_is_expiring_soon(self, operator, value):
        if operator in ('in', 'not in'):
            values = list(value or [])
            has_true = True in values
            has_false = False in values
            if has_true and has_false:
                return [] if operator == 'in' else [('id', '=', 0)]
            if not values:
                return [('id', 'in', [])] if operator == 'in' else []
            wanted = has_true
            if operator == 'not in':
                wanted = not wanted
            return self._expiring_domain(wanted)
        if operator == '=':
            return self._expiring_domain(bool(value))
        if operator == '!=':
            return self._expiring_domain(not bool(value))
        return [('id', '=', 0)]

    # ------------------------------------------------------------------
    # Création / écriture : gardes pré-écriture avant super()
    # ------------------------------------------------------------------
    def _check_contract_values(self, vals, records=None):
        """Contrôles de plage et de cohérence prix/mode sur un vals.

        ``records`` (write) : valeurs fusionnées avec l'existant pour
        les champs absents du vals.
        """
        def _val(field, default=None):
            if records and field not in vals:
                return records[field]
            return vals.get(field, default)

        start_date = _val('start_date')
        end_date = _val('end_date')
        if start_date and end_date and end_date < start_date:
            raise ValidationError(_(
                'La date de fin %(end)s est antérieure à la date de '
                'début %(start)s du contrat.',
                end=end_date, start=start_date))
        day_of_month = _val('day_of_month')
        if day_of_month is not None and not 1 <= day_of_month <= 28:
            raise ValidationError(_(
                'Le jour de tournée mensuel « %(day)s » doit être '
                'compris entre 1 et 28.', day=day_of_month))
        threshold = _val('filling_threshold_pct')
        if threshold is not None and not 0 <= threshold <= 100:
            raise ValidationError(_(
                'Le seuil de remplissage « %(value)s %% » doit être '
                'compris entre 0 et 100.', value=threshold))
        mode = _val('mode', 'buy')
        buy_price = _val('buy_price_per_litre', 0.0) or 0.0
        service_price = _val('service_price_per_litre', 0.0) or 0.0
        if mode in ('buy', 'mixed') and buy_price <= 0:
            raise ValidationError(_(
                'Le prix d\'achat au litre doit être supérieur à 0 '
                'en mode achat/mixte (contrat « %(name)s »).',
                name=_val('name') or _('nouveau')))
        if mode == 'service' and service_price <= 0:
            raise ValidationError(_(
                'Le prix de service au litre doit être supérieur à 0 '
                'en mode service pur (contrat « %(name)s »).',
                name=_val('name') or _('nouveau')))
        frequency = _val('frequency', 'weekly')
        if frequency in ('weekly', 'biweekly') and not _val('weekday'):
            raise ValidationError(_(
                'Le jour de tournée est requis en fréquence '
                'hebdomadaire ou bimensuelle.'))

    @api.model_create_multi
    def create(self, vals_list):
        assign_sequences(self.env, vals_list, 'name', 'uco.contract')
        check_code_uniqueness(
            self.env, 'uco.contract', 'name', vals_list, mutate=False)
        for vals in vals_list:
            self._check_contract_values(vals)
        return super().create(vals_list)

    def write(self, vals):
        for record in self:
            self._check_contract_values(vals, records=record)
        if vals.get('name'):
            check_code_uniqueness(
                self.env, 'uco.contract', 'name', [dict(vals)],
                mutate=False, exclude_ids=self.ids)
        return super().write(vals)

    @api.constrains('start_date', 'end_date', 'day_of_month',
                    'filling_threshold_pct', 'mode',
                    'buy_price_per_litre', 'service_price_per_litre',
                    'frequency', 'weekday', 'name', 'company_id')
    def _constrains_contract(self):
        for contract in self:
            vals = {
                'name': contract.name,
                'start_date': contract.start_date,
                'end_date': contract.end_date,
                'day_of_month': contract.day_of_month,
                'filling_threshold_pct': contract.filling_threshold_pct,
                'mode': contract.mode,
                'buy_price_per_litre': contract.buy_price_per_litre,
                'service_price_per_litre':
                    contract.service_price_per_litre,
                'frequency': contract.frequency,
                'weekday': contract.weekday,
            }
            self._check_contract_values(vals)
            duplicate = self.env['uco.contract'].with_context(
                active_test=False).search([
                    ('id', '!=', contract.id),
                    ('company_id', '=', contract.company_id.id),
                    ('name', '=', contract.name),
                ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'La référence de contrat « %(name)s » existe déjà '
                    'pour cette société.', name=contract.name))

    def unlink(self):
        check_access_guard(self, 'unlink')
        for contract in self:
            if contract.pickup_ids.filtered(
                    lambda pickup: pickup.state == 'validated'):
                raise ValidationError(_(
                    'Le contrat « %(name)s » a des enlèvements '
                    'validés : il ne peut pas être supprimé.',
                    name=contract.name))
            if contract.state not in ('draft', 'cancelled'):
                raise ValidationError(_(
                    'Seul un contrat brouillon ou annulé sans '
                    'enlèvement validé peut être supprimé '
                    '(« %(name)s »).', name=contract.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Workflow (§8.1)
    # ------------------------------------------------------------------
    def action_activate(self):
        today = fields.Date.context_today(self)
        for contract in self:
            if contract.state != 'draft':
                raise UserError(_(
                    'Seul un contrat brouillon peut être activé '
                    '(« %(name)s »).', name=contract.name))
            if contract.end_date and contract.end_date < today:
                raise UserError(_(
                    'Le contrat « %(name)s » est déjà terminé '
                    '(fin le %(end)s) : activation impossible.',
                    name=contract.name, end=contract.end_date))
            self._check_contract_values({}, records=contract)
        self.write({'state': 'active'})
        return True

    def _cancel_future_planned_pickups(self):
        today = fields.Date.context_today(self)
        future = self.pickup_ids.filtered(
            lambda pickup: pickup.state == 'planned'
            and pickup.scheduled_date and pickup.scheduled_date > today)
        if future:
            future.write({'state': 'cancelled'})
        return future

    def action_end(self):
        for contract in self:
            if contract.state != 'active':
                raise UserError(_(
                    'Seul un contrat actif peut être terminé '
                    '(« %(name)s »).', name=contract.name))
        self._cancel_future_planned_pickups()
        self.write({'state': 'ended'})
        return True

    def action_cancel(self):
        require_manager(self.env)
        for contract in self:
            if contract.state not in ('draft', 'active'):
                raise UserError(_(
                    'Seul un contrat brouillon ou actif peut être '
                    'annulé (« %(name)s »).', name=contract.name))
            if contract.pickup_ids.filtered(
                    lambda pickup: pickup.state == 'validated'):
                raise ValidationError(_(
                    'Le contrat « %(name)s » a des enlèvements '
                    'validés : annulation impossible.',
                    name=contract.name))
            if not (contract.cancellation_reason or '').strip():
                raise ValidationError(_(
                    'Le motif d\'annulation est requis pour annuler '
                    'le contrat « %(name)s ».', name=contract.name))
        self._cancel_future_planned_pickups()
        self.write({'state': 'cancelled'})
        return True

# -*- coding: utf-8 -*-
"""Enlèvements terrain — ``uco.pickup`` (+ lignes contenants et bac).

Modèle pivot : workflow planned → collected → validated (portes
qualité du contrôle dépôt), brouillons d'achat/service idempotents,
entrée de cuve, dashboard OWL et crons quotidiens.
"""

from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .uco_utils import (
    check_access_guard,
    get_journal,
    get_product_account,
    inherit_company_id,
    normalize_location,
    require_manager,
    schedule_open_activity,
)

PRICE_DIGITS = (16, 4)
WEEKDAY_ORDER = {
    'mon': 0, 'tue': 1, 'wed': 2, 'thu': 3, 'fri': 4, 'sat': 5, 'sun': 6,
}
FULL_ALERT_SUMMARY = 'Contenant plein depuis plus de 48 h'
EXPIRING_ALERT_SUMMARY = 'Contrat échéant dans moins de 30 jours'
LOCKED_PICKUP_FIELDS = {
    'contract_id', 'scheduled_date', 'depot_tank_id',
    'override_buy_price_per_litre', 'override_reason',
    'pickup_line_ids', 'grease_line_ids',
    'signed_by_name', 'signed_at', 'state', 'driver_id', 'vehicle_text',
}


def _date_key(value):
    """Clé de date comparable pour les gardes (date ou chaîne ISO)."""
    if not value:
        return ''
    return str(value)[:10]


def _check_pickup_not_locked(pickups, what):
    locked = pickups.filtered(
        lambda pickup: pickup.state in ('validated', 'cancelled'))
    if locked:
        raise ValidationError(_(
            'L\'enlèvement « %(name)s » est %(state)s : %(what)s '
            'interdit (seules les observations de contrôle et les '
            'pièces jointes restent modifiables).',
            name=locked[:1].name, state=locked[:1].state, what=what))


class UcoPickupLine(models.Model):
    _name = 'uco.pickup.line'
    _description = 'Ligne contenant d\'un enlèvement'
    _order = 'sequence, id'
    _check_company_auto = True

    pickup_id = fields.Many2one(
        'uco.pickup', string='Enlèvement', required=True,
        ondelete='cascade', check_company=True)
    container_id = fields.Many2one(
        'uco.container', string='Contenant', required=True,
        ondelete='restrict', check_company=True)
    company_id = fields.Many2one(
        'res.company', string='Société', related='pickup_id.company_id',
        store=True, readonly=True, index=True)
    presented_litres = fields.Float(
        string='Litres présentés', default=0.0, digits=(16, 2),
        required=True)
    accepted_litres = fields.Float(
        string='Litres acceptés', default=0.0, digits=(16, 2),
        required=True)
    quality_code = fields.Selection([
        ('conforming', 'Conforme'),
        ('water_waste', 'Eau-déchets (refus)'),
        ('suspect', 'Suspect'),
    ], string='Qualité', required=True, default='conforming')
    refusal_reason = fields.Text(string='Motif du refus')
    adjustment_reason = fields.Text(string='Motif d\'ajustement')
    photo_attachment_id = fields.Many2one(
        'ir.attachment', string='Photo du contenant',
        ondelete='set null', domain="[('type', '=', 'binary')]")
    is_refusal = fields.Boolean(
        string='Refus contamination', compute='_compute_is_refusal',
        store=True, index=True)
    amount_litres_price = fields.Float(
        string='Montant ligne (€)', compute='_compute_amount_litres_price',
        store=True, digits=(16, 2))
    sequence = fields.Integer(string='Séquence', default=10)

    _sql_constraints = [
        ('uco_pickup_line_container_unique',
         'UNIQUE(pickup_id, container_id)',
         'Ce contenant figure déjà sur cet enlèvement.'),
        ('uco_pickup_line_litres_check',
         'CHECK(presented_litres >= 0 AND accepted_litres >= 0 '
         'AND accepted_litres <= presented_litres)',
         'Les litres acceptés doivent être compris entre 0 et les '
         'litres présentés.'),
    ]

    @api.depends('quality_code')
    def _compute_is_refusal(self):
        for line in self:
            line.is_refusal = line.quality_code == 'water_waste'

    @api.depends('accepted_litres',
                 'pickup_id.effective_buy_price_per_litre')
    def _compute_amount_litres_price(self):
        for line in self:
            line.amount_litres_price =(
                (line.accepted_litres or 0.0)
                * (line.pickup_id.effective_buy_price_per_litre or 0.0))

    def _pre_values(self, vals):
        presented = vals.get('presented_litres', 0.0) or 0.0
        accepted = vals.get('accepted_litres', 0.0) or 0.0
        if presented < 0 or accepted < 0:
            raise ValidationError(_(
                'Les litres présentés/acceptés ne peuvent pas être '
                'négatifs (contenant %(name)s).',
                name=vals.get('container_id') or _('ligne')))
        if accepted > presented:
            raise ValidationError(_(
                'Les litres acceptés (%(accepted)s) dépassent les '
                'litres présentés (%(presented)s).',
                accepted=accepted, presented=presented))
        if (vals.get('quality_code') == 'water_waste' and accepted):
            raise ValidationError(_(
                'Une ligne « eau-déchets » refusée doit avoir 0 litre '
                'accepté (reçu %(accepted)s).', accepted=accepted))

    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(
            self.env, vals_list, 'pickup_id', 'uco.pickup')
        pickup_ids = {
            vals['pickup_id'] for vals in vals_list if vals.get('pickup_id')}
        pickups = self.env['uco.pickup'].browse(sorted(pickup_ids))
        _check_pickup_not_locked(pickups, 'la création de ligne')
        # Unicité (enlèvement, contenant) : intra-lot puis base.
        seen = set()
        for vals in vals_list:
            key = (vals.get('pickup_id'), vals.get('container_id'))
            if key in seen:
                raise ValidationError(_(
                    'Contenant en doublon sur le même enlèvement '
                    '(lot de création, enlèvement id %(pickup)s).',
                    pickup=vals.get('pickup_id')))
            seen.add(key)
            self._pre_values(vals)
        if pickup_ids:
            existing = self.with_context(
                active_test=False).search([
                    ('pickup_id', 'in', sorted(pickup_ids))])
            existing_keys = {
                (line.pickup_id.id, line.container_id.id)
                for line in existing}
            for key in seen:
                if key in existing_keys:
                    container = self.env['uco.container'].browse(
                        key[1])
                    raise ValidationError(_(
                        'Le contenant « %(code)s » figure déjà sur '
                        'l\'enlèvement %(name)s.',
                        code=container.code or key[1],
                        name=pickups.browse(key[0]).name or key[0]))
        return super().create(vals_list)

    _LOCKED_LINE_FIELDS = {
        'container_id', 'presented_litres', 'accepted_litres',
        'quality_code', 'refusal_reason', 'adjustment_reason',
        'photo_attachment_id', 'sequence', 'pickup_id',
    }

    def write(self, vals):
        if self._LOCKED_LINE_FIELDS.intersection(vals):
            _check_pickup_not_locked(
                self.mapped('pickup_id'), 'la modification de ligne')
        return super().write(vals)

    @api.constrains('presented_litres', 'accepted_litres',
                    'quality_code', 'container_id', 'pickup_id')
    def _constrains_line(self):
        for line in self:
            if line.presented_litres < 0 or line.accepted_litres < 0:
                raise ValidationError(_(
                    'Les litres présentés/acceptés ne peuvent pas '
                    'être négatifs (contenant « %(code)s »).',
                    code=line.container_id.code))
            if line.accepted_litres > line.presented_litres:
                raise ValidationError(_(
                    'Contenant « %(code)s » : litres acceptés '
                    '%(accepted)s supérieurs aux litres présentés '
                    '%(presented)s.',
                    code=line.container_id.code,
                    accepted=line.accepted_litres,
                    presented=line.presented_litres))
            if line.quality_code == 'water_waste' \
                    and line.accepted_litres:
                raise ValidationError(_(
                    'Contenant « %(code)s » refusé (eau-déchets) : '
                    'les litres acceptés doivent être à 0.',
                    code=line.container_id.code))
            if (line.container_id and line.pickup_id
                    and line.container_id.contract_id
                    != line.pickup_id.contract_id):
                raise ValidationError(_(
                    'Le contenant « %(code)s » appartient au contrat '
                    '%(other)s et ne peut pas figurer sur un '
                    'enlèvement du contrat %(name)s.',
                    code=line.container_id.code,
                    other=line.container_id.contract_id.name,
                    name=line.pickup_id.contract_id.name))

    def unlink(self):
        check_access_guard(self, 'unlink')
        _check_pickup_not_locked(
            self.mapped('pickup_id'), 'la suppression de ligne')
        return super().unlink()


class UcoPickupGreaseLine(models.Model):
    _name = 'uco.pickup.grease.line'
    _description = 'Ligne bac à graisse d\'un enlèvement'
    _order = 'id'
    _check_company_auto = True

    pickup_id = fields.Many2one(
        'uco.pickup', string='Enlèvement', required=True,
        ondelete='cascade', check_company=True)
    company_id = fields.Many2one(
        'res.company', string='Société', related='pickup_id.company_id',
        store=True, readonly=True, index=True)
    location = fields.Char(
        string='Emplacement', required=True,
        default='Bac à graisse principal')
    volume_m3 = fields.Float(
        string='Volume pompé (m³)', default=0.0, digits=(16, 3),
        required=True)
    cleaning_done = fields.Boolean(
        string='Nettoyage effectué', default=False)
    notes = fields.Text(string='Notes')

    _sql_constraints = [
        ('uco_grease_line_location_unique',
         'UNIQUE(pickup_id, location)',
         'Cet emplacement de bac à graisse figure déjà sur cet '
         'enlèvement.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(
            self.env, vals_list, 'pickup_id', 'uco.pickup')
        pickup_ids = {
            vals['pickup_id'] for vals in vals_list if vals.get('pickup_id')}
        pickups = self.env['uco.pickup'].browse(sorted(pickup_ids))
        _check_pickup_not_locked(pickups, 'la création de ligne bac')
        seen = set()
        for vals in vals_list:
            if vals.get('location') is not None:
                vals['location'] = normalize_location(vals['location'])
            if (vals.get('volume_m3') or 0.0) < 0:
                raise ValidationError(_(
                    'Le volume du bac à graisse ne peut pas être '
                    'négatif (reçu %(volume)s m³).',
                    volume=vals.get('volume_m3')))
            key = (vals.get('pickup_id'),
                   (vals.get('location') or '').upper())
            if key in seen:
                raise ValidationError(_(
                    'Emplacement de bac « %(location)s » en doublon '
                    'dans le lot de création pour cet enlèvement.',
                    location=vals.get('location')))
            seen.add(key)
        if pickup_ids:
            existing = self.with_context(
                active_test=False).search([
                    ('pickup_id', 'in', sorted(pickup_ids))])
            existing_keys = {
                (line.pickup_id.id, (line.location or '').upper())
                for line in existing}
            for key in seen:
                if key in existing_keys:
                    raise ValidationError(_(
                        'L\'emplacement de bac « %(location)s » figure '
                        'déjà sur l\'enlèvement %(name)s.',
                        location=key[1],
                        name=pickups.browse(key[0]).name or key[0]))
        return super().create(vals_list)

    def write(self, vals):
        if {'location', 'volume_m3', 'cleaning_done',
                'pickup_id'} & set(vals):
            _check_pickup_not_locked(
                self.mapped('pickup_id'), 'la modification de ligne bac')
        if vals.get('location') is not None:
            vals = dict(vals)
            vals['location'] = normalize_location(vals['location'])
            wanted = vals['location'].upper()
            others = self.with_context(active_test=False).search([
                ('pickup_id', 'in', self.mapped('pickup_id').ids),
                ('id', 'not in', self.ids),
            ])
            for other in others:
                if (other.location or '').upper() == wanted:
                    raise ValidationError(_(
                        'L\'emplacement de bac « %(location)s » figure '
                        'déjà sur l\'enlèvement %(name)s.',
                        location=vals['location'],
                        name=other.pickup_id.name))
        return super().write(vals)

    @api.constrains('volume_m3')
    def _constrains_volume(self):
        for line in self:
            if line.volume_m3 < 0:
                raise ValidationError(_(
                    'Le volume du bac à graisse « %(location)s » ne '
                    'peut pas être négatif.', location=line.location))

    def unlink(self):
        check_access_guard(self, 'unlink')
        _check_pickup_not_locked(
            self.mapped('pickup_id'), 'la suppression de ligne bac')
        return super().unlink()


class UcoPickup(models.Model):
    _name = 'uco.pickup'
    _description = 'Enlèvement d\'huile usagée'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'scheduled_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='N° d\'enlèvement', required=True, default=False,
        copy=False, readonly=True, index=True)
    contract_id = fields.Many2one(
        'uco.contract', string='Contrat', required=True,
        ondelete='restrict', check_company=True, tracking=True)
    partner_id = fields.Many2one(
        'res.partner', string='Site visité',
        related='contract_id.partner_id', store=True, readonly=True)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True,
        default=lambda self: self.env.company, index=True,
        ondelete='restrict')
    scheduled_date = fields.Date(
        string='Date planifiée', required=True, index=True,
        default=lambda self: fields.Date.context_today(self),
        tracking=True)
    actual_date = fields.Datetime(string='Date réelle d\'enlèvement')
    validated_at = fields.Datetime(
        string='Validé le', index=True,
        help='Date d\'effet des périodes (dashboard, relevé mensuel).')
    driver_id = fields.Many2one(
        'res.users', string='Chauffeur', required=True,
        ondelete='restrict', domain="[('active', '=', True)]",
        default=lambda self: self.env.user.id)
    vehicle_text = fields.Char(string='Véhicule (texte libre)')
    depot_tank_id = fields.Many2one(
        'uco.depot.tank', string='Cuve de déversement',
        ondelete='restrict', check_company=True,
        domain="[('company_id', '=', company_id)]")
    state = fields.Selection([
        ('planned', 'Planifié'),
        ('collected', 'Enlevé'),
        ('validated', 'Validé'),
        ('cancelled', 'Annulé'),
    ], string='État', required=True, default='planned', copy=False,
        tracking=True, index=True)
    pickup_line_ids = fields.One2many(
        'uco.pickup.line', 'pickup_id', string='Lignes contenants')
    grease_line_ids = fields.One2many(
        'uco.pickup.grease.line', 'pickup_id',
        string='Lignes bac à graisse')
    total_presented_litres = fields.Float(
        string='Litres présentés', compute='_compute_totals', store=True,
        digits=(16, 2))
    total_accepted_litres = fields.Float(
        string='Litres acceptés', compute='_compute_totals', store=True,
        digits=(16, 2))
    total_validated_litres = fields.Float(
        string='Litres validés', compute='_compute_totals', store=True,
        digits=(16, 2))
    total_grease_m3 = fields.Float(
        string='Total bac (m³)', compute='_compute_totals', store=True,
        digits=(16, 3))
    effective_buy_price_per_litre = fields.Float(
        string='Prix d\'achat effectif (€/L)',
        compute='_compute_effective_buy_price', store=True,
        digits=PRICE_DIGITS)
    override_buy_price_per_litre = fields.Float(
        string='Surcharge prix d\'achat (€/L)', digits=PRICE_DIGITS)
    override_reason = fields.Text(string='Motif de la surcharge')
    purchase_amount = fields.Float(
        string='Montant achat attendu (€)', compute='_compute_amounts',
        store=True, digits=(16, 2))
    service_amount = fields.Float(
        string='Montant service attendu (€)', compute='_compute_amounts',
        store=True, digits=(16, 2))
    signed_by_name = fields.Char(string='Signé par (nom saisi sur site)')
    signed_at = fields.Datetime(string='Signé le')
    purchase_move_id = fields.Many2one(
        'account.move', string='Brouillon d\'achat', ondelete='set null',
        readonly=True, copy=False)
    service_invoice_id = fields.Many2one(
        'account.move', string='Brouillon de service',
        ondelete='set null', readonly=True, copy=False)
    movement_ids = fields.One2many(
        'uco.depot.movement', 'pickup_id', string='Entrées de cuve')
    control_notes = fields.Text(string='Observations du contrôle dépôt')
    cancellation_reason = fields.Text(string='Motif d\'annulation')
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('uco_pickup_contract_date_unique',
         'UNIQUE(contract_id, scheduled_date, company_id)',
         'Un enlèvement existe déjà pour ce contrat à cette date '
         'planifiée.'),
    ]

    # ------------------------------------------------------------------
    # Computes stockés
    # ------------------------------------------------------------------
    @api.depends('state', 'pickup_line_ids.presented_litres',
                 'pickup_line_ids.accepted_litres',
                 'grease_line_ids.volume_m3')
    def _compute_totals(self):
        for pickup in self:
            pickup.total_presented_litres = sum(
                pickup.pickup_line_ids.mapped('presented_litres'))
            pickup.total_accepted_litres = sum(
                pickup.pickup_line_ids.mapped('accepted_litres'))
            pickup.total_validated_litres = (
                pickup.total_accepted_litres
                if pickup.state == 'validated' else 0.0)
            pickup.total_grease_m3 = sum(
                pickup.grease_line_ids.mapped('volume_m3'))

    @api.depends('override_buy_price_per_litre',
                 'contract_id.buy_price_per_litre')
    def _compute_effective_buy_price(self):
        for pickup in self:
            if pickup.override_buy_price_per_litre:
                pickup.effective_buy_price_per_litre = (
                    pickup.override_buy_price_per_litre)
            else:
                pickup.effective_buy_price_per_litre = (
                    pickup.contract_id.buy_price_per_litre or 0.0)

    @api.depends('total_validated_litres',
                 'effective_buy_price_per_litre', 'contract_id.mode',
                 'contract_id.service_price_per_litre')
    def _compute_amounts(self):
        for pickup in self:
            mode = pickup.contract_id.mode
            pickup.purchase_amount = (
                pickup.total_validated_litres
                * (pickup.effective_buy_price_per_litre or 0.0)
                if mode in ('buy', 'mixed') else 0.0)
            pickup.service_amount = (
                pickup.total_validated_litres
                * (pickup.contract_id.service_price_per_litre or 0.0)
                if mode in ('service', 'mixed') else 0.0)

    # ------------------------------------------------------------------
    # Création : séquence, héritages, garde anti-doublon contrat/date
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'uco.pickup')
        contract_ids = {
            vals['contract_id'] for vals in vals_list
            if vals.get('contract_id')}
        contracts = self.env['uco.contract'].browse(
            sorted(contract_ids))
        contract_by_id = {contract.id: contract for contract in contracts}
        seen = set()
        for vals in vals_list:
            if not vals.get('scheduled_date'):
                vals['scheduled_date'] = fields.Date.context_today(self)
            contract = contract_by_id.get(vals.get('contract_id'))
            if contract:
                if not vals.get('company_id'):
                    vals['company_id'] = contract.company_id.id
                if not vals.get('driver_id'):
                    vals['driver_id'] = (
                        contract.driver_id.id or self.env.user.id)
                if not vals.get('depot_tank_id') \
                        and contract.default_tank_id:
                    vals['depot_tank_id'] = contract.default_tank_id.id
            key = (vals.get('contract_id'),
                   _date_key(vals.get('scheduled_date')),
                   vals.get('company_id') or self.env.company.id)
            if key in seen:
                raise ValidationError(_(
                    'Enlèvement en doublon dans le lot pour le contrat '
                    '%(name)s à la date %(date)s.',
                    name=contract.name if contract else key[0],
                    date=key[1]))
            seen.add(key)
        if contract_ids:
            existing = self.with_context(active_test=False).search([
                ('contract_id', 'in', sorted(contract_ids))])
            existing_keys = {
                (pickup.contract_id.id,
                 _date_key(pickup.scheduled_date),
                 pickup.company_id.id)
                for pickup in existing}
            for key in seen:
                if key in existing_keys:
                    contract = contract_by_id.get(key[0])
                    raise ValidationError(_(
                        'Un enlèvement existe déjà pour le contrat '
                        '%(name)s à la date planifiée %(date)s '
                        '(doublon bloqué avant création).',
                        name=contract.name if contract else key[0],
                        date=key[1]))
        return super().create(vals_list)

    def write(self, vals):
        offending = LOCKED_PICKUP_FIELDS.intersection(vals)
        if offending:
            for pickup in self:
                if pickup.state in ('validated', 'cancelled'):
                    raise ValidationError(_(
                        'L\'enlèvement « %(name)s » est %(state)s : '
                        'les champs %(fields)s sont verrouillés '
                        '(seules les observations de contrôle restent '
                        'modifiables).',
                        name=pickup.name, state=pickup.state,
                        fields=', '.join(sorted(offending))))
        # Garde anti-doublon (contrat, date) sur valeurs fusionnées.
        if {'contract_id', 'scheduled_date',
                'company_id'} & set(vals):
            candidates = []
            for pickup in self:
                candidates.append((
                    vals.get('contract_id', pickup.contract_id.id),
                    _date_key(vals.get(
                        'scheduled_date', pickup.scheduled_date)),
                    vals.get('company_id', pickup.company_id.id)))
            seen = set()
            for key in candidates:
                if key in seen:
                    raise ValidationError(_(
                        'Doublon d\'enlèvement (contrat, date '
                        'planifiée) dans le lot d\'écriture.'))
                seen.add(key)
            others = self.with_context(active_test=False).search([
                ('contract_id', 'in',
                 list({key[0] for key in candidates})),
                ('id', 'not in', self.ids),
            ])
            other_keys = {
                (pickup.contract_id.id,
                 _date_key(pickup.scheduled_date),
                 pickup.company_id.id)
                for pickup in others}
            if seen & other_keys:
                raise ValidationError(_(
                    'Un autre enlèvement existe déjà pour ce contrat '
                    'à cette date planifiée : écriture refusée.'))
        return super().write(vals)

    @api.constrains('override_buy_price_per_litre', 'override_reason')
    def _constrains_override(self):
        for pickup in self:
            if pickup.override_buy_price_per_litre \
                    and not (pickup.override_reason or '').strip():
                raise ValidationError(_(
                    'La surcharge de prix d\'achat de l\'enlèvement '
                    '« %(name)s » exige un motif saisi '
                    '(champ « Motif de la surcharge »).',
                    name=pickup.name))

    def unlink(self):
        check_access_guard(self, 'unlink')
        for pickup in self:
            if pickup.state == 'validated':
                raise ValidationError(_(
                    'L\'enlèvement validé « %(name)s » ne peut pas '
                    'être supprimé.', name=pickup.name))
            if pickup.movement_ids:
                raise ValidationError(_(
                    'L\'enlèvement « %(name)s » a des mouvements de '
                    'cuve : suppression impossible.', name=pickup.name))
            if pickup.purchase_move_id or pickup.service_invoice_id:
                raise ValidationError(_(
                    'L\'enlèvement « %(name)s » a un brouillon lié : '
                    'suppression impossible.', name=pickup.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Workflow (§8.2) — collecte
    # ------------------------------------------------------------------
    def _check_lines_coherent(self):
        for pickup in self:
            for line in pickup.pickup_line_ids:
                if line.accepted_litres > line.presented_litres:
                    raise ValidationError(_(
                        'Enlèvement « %(name)s », contenant '
                        '« %(code)s » : litres acceptés supérieurs '
                        'aux litres présentés.',
                        name=pickup.name, code=line.container_id.code))
                if not line.quality_code:
                    raise ValidationError(_(
                        'Enlèvement « %(name)s », contenant '
                        '« %(code)s » : code qualité manquant.',
                        name=pickup.name, code=line.container_id.code))

    def action_collect(self):
        for pickup in self:
            if pickup.state != 'planned':
                raise UserError(_(
                    'Seul un enlèvement planifié peut être marqué '
                    'enlevé (« %(name)s »).', name=pickup.name))
            if not pickup.pickup_line_ids and not pickup.grease_line_ids:
                raise UserError(_(
                    'L\'enlèvement « %(name)s » n\'a aucune ligne '
                    '(contenant ou bac) : saisie terrain requise '
                    'avant de le marquer enlevé.', name=pickup.name))
        self._check_lines_coherent()
        now = fields.Datetime.now()
        to_full = self.env['uco.container']
        for pickup in self:
            to_full |= pickup.pickup_line_ids.filtered(
                lambda line: line.presented_litres > 0
            ).mapped('container_id')
        self.write({'state': 'collected', 'actual_date': now})
        if to_full:
            to_full._set_status('full')
        return True

    def action_cancel(self):
        for pickup in self:
            if pickup.state not in ('planned', 'collected'):
                raise UserError(_(
                    'Seul un enlèvement planifié ou enlevé peut être '
                    'annulé (« %(name)s »).', name=pickup.name))
            if pickup.state == 'collected':
                require_manager(self.env)
            if not (pickup.cancellation_reason or '').strip():
                raise ValidationError(_(
                    'Le motif d\'annulation est requis pour annuler '
                    'l\'enlèvement « %(name)s ».', name=pickup.name))
        self.write({'state': 'cancelled'})
        return True

    # ------------------------------------------------------------------
    # Validation dépôt (§8.2.1 gates + §7.2/§7.3 effets atomiques)
    # ------------------------------------------------------------------
    def _validation_gates(self):
        """Toutes les portes dures, avant la moindre création."""
        for pickup in self:
            if not pickup.pickup_line_ids \
                    and not pickup.grease_line_ids:
                raise UserError(_(
                    'L\'enlèvement « %(name)s » ne contient aucune '
                    'ligne : validation impossible.', name=pickup.name))
            for line in pickup.pickup_line_ids:
                label = _('enlèvement %(name)s, contenant '
                          '%(code)s') % {
                              'name': pickup.name,
                              'code': line.container_id.code}
                if line.quality_code == 'water_waste':
                    if line.accepted_litres:
                        raise UserError(_(
                            'Refus contamination (%(label)s) : les '
                            'litres acceptés doivent être à 0.')
                            % {'label': label})
                    if not (line.refusal_reason or '').strip():
                        raise UserError(_(
                            'Refus contamination sans motif '
                            '(%(label)s) : validation bloquée.')
                            % {'label': label})
                elif line.accepted_litres < line.presented_litres:
                    if not (line.adjustment_reason or '').strip():
                        raise UserError(_(
                            'Écart accepté/présenté sans motif '
                            '(%(label)s) : validation bloquée.')
                            % {'label': label})
            if not (pickup.signed_by_name or '').strip() \
                    or not pickup.signed_at:
                raise UserError(_(
                    'L\'enlèvement « %(name)s » doit être signé sur '
                    'site (nom saisi et date) avant validation.',
                    name=pickup.name))
            if pickup.total_accepted_litres > 0 \
                    and not pickup.depot_tank_id:
                raise UserError(_(
                    'L\'enlèvement « %(name)s » a des litres acceptés '
                    'mais aucune cuve de déversement : validation '
                    'impossible.', name=pickup.name))

    def _draft_specs(self, litres):
        """Brouillons requis pour un enlèvement (avant création)."""
        self.ensure_one()
        contract = self.contract_id
        specs = []
        if litres > 0 and contract.mode in ('buy', 'mixed'):
            price = self.effective_buy_price_per_litre or 0.0
            if litres * price > 0:
                specs.append({
                    'kind': 'purchase', 'move_type': 'in_invoice',
                    'journal_type': 'purchase', 'account_kind': 'expense',
                    'product': contract.purchase_product_id,
                    'quantity': litres, 'price_unit': price,
                    'error_product': _(
                        'Produit d\'achat manquant sur le contrat '
                        '%(name)s : brouillon d\'achat impossible.',
                        name=contract.name),
                })
        if litres > 0 and contract.mode in ('service', 'mixed') \
                and (contract.service_price_per_litre or 0.0) > 0:
            specs.append({
                'kind': 'service', 'move_type': 'out_invoice',
                'journal_type': 'sale', 'account_kind': 'income',
                'product': contract.service_product_id,
                'quantity': litres,
                'price_unit': contract.service_price_per_litre,
                'error_product': _(
                    'Produit de service manquant sur le contrat '
                    '%(name)s : brouillon de service impossible.',
                    name=contract.name),
            })
        return specs

    def _prepare_draft(self, spec):
        """Journal + compte d'un brouillon (erreurs bloquantes)."""
        if not spec['product']:
            raise UserError(spec['error_product'])
        journal = get_journal(
            self.env, spec['journal_type'], self.company_id)
        if not journal:
            raise UserError(_(
                'Aucun journal « %(type)s » pour la société '
                '%(company)s : brouillon impossible pour '
                'l\'enlèvement « %(name)s ».',
                type=spec['journal_type'], company=self.company_id.name,
                name=self.name))
        account = get_product_account(
            self.env, spec['product'], self.company_id,
            spec['account_kind'])
        if not account:
            raise UserError(_(
                'Aucun compte comptable pour le produit '
                '« %(product)s » (société %(company)s) : brouillon '
                'impossible pour l\'enlèvement « %(name)s ».',
                product=spec['product'].display_name,
                company=self.company_id.name, name=self.name))
        spec['journal'] = journal
        spec['account'] = account
        return spec

    def _find_existing_move(self, move_type):
        """Verrou idempotence n°2 : même ref, partenaire, société, type."""
        return self.env['account.move'].search([
            ('move_type', '=', move_type),
            ('ref', '=', self.name),
            ('partner_id', '=', self.partner_id.id),
            ('company_id', '=', self.company_id.id),
        ], limit=1, order='id')

    def _create_or_find_draft(self, spec):
        linked = (self.purchase_move_id if spec['kind'] == 'purchase'
                  else self.service_invoice_id)
        if linked:
            return linked
        existing = self._find_existing_move(spec['move_type'])
        if existing:
            return existing
        line_vals = {
            'product_id': spec['product'].id,
            'name': spec['product'].display_name,
            'quantity': spec['quantity'],
            'price_unit': spec['price_unit'],
            'account_id': spec['account'].id,
            'tax_ids': [fields.Command.set([])],
        }
        return self.env['account.move'].create({
            'move_type': spec['move_type'],
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'journal_id': spec['journal'].id,
            'invoice_date': fields.Date.context_today(self),
            'ref': self.name,
            'invoice_line_ids': [fields.Command.create(line_vals)],
        })

    def action_validate(self):
        require_manager(self.env)
        for pickup in self:
            if pickup.state != 'collected':
                raise UserError(_(
                    'Seul un enlèvement enlevé (collected) peut être '
                    'validé par le contrôle dépôt (« %(name)s »).',
                    name=pickup.name))
        self._check_lines_coherent()
        self._validation_gates()
        now = fields.Datetime.now()
        # Phase 1 : préparer tous les brouillons (produits, journaux,
        # comptes) AVANT la moindre création — tout ou rien.
        prepared = {}
        for pickup in self:
            litres = sum(pickup.pickup_line_ids.mapped(
                'accepted_litres'))
            prepared[pickup.id] = (
                litres,
                [pickup._prepare_draft(spec)
                 for spec in pickup._draft_specs(litres)])
        # Phase 2 : créations et bascules, dans la même transaction.
        for pickup in self:
            litres, specs = prepared[pickup.id]
            purchase_move = pickup.env['account.move']
            service_move = pickup.env['account.move']
            for spec in specs:
                move = pickup._create_or_find_draft(spec)
                if spec['kind'] == 'purchase':
                    purchase_move = move
                else:
                    service_move = move
            if litres > 0:
                pickup.env['uco.depot.movement'].create({
                    'tank_id': pickup.depot_tank_id.id,
                    'movement_type': 'in',
                    'quantity_litres': litres,
                    'movement_date': now,
                    'partner_id': pickup.partner_id.id,
                    'pickup_id': pickup.id,
                    'description': pickup.name,
                })
            to_empty = pickup.env['uco.container']
            to_full = pickup.env['uco.container']
            for line in pickup.pickup_line_ids:
                if line.accepted_litres > 0:
                    to_empty |= line.container_id
                elif line.presented_litres > 0:
                    to_full |= line.container_id
            pickup.write({
                'state': 'validated',
                'validated_at': now,
                'purchase_move_id': purchase_move.id or False,
                'service_invoice_id': service_move.id or False,
            })
            if to_empty:
                to_empty._set_status('empty')
            if to_full:
                # Refus ou 0 accepté : le contenant reste plein.
                to_full._set_status('full')
        return True

    # ------------------------------------------------------------------
    # Dashboard (§10) — exactement 13 clés
    # ------------------------------------------------------------------
    def _full_container_ids(self, today):
        containers = self.env['uco.container'].search([
            ('status', '=', 'full'),
            ('company_id', 'in', self.env.companies.ids),
        ])
        if not containers:
            return set()
        lines = self.env['uco.pickup.line'].search([
            ('container_id', 'in', containers.ids),
            ('pickup_id.state', 'in', ('planned', 'collected')),
            ('pickup_id.scheduled_date', '<=',
             today - timedelta(days=2)),
        ])
        return set(lines.mapped('container_id').ids)

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        prev_month = (month_start - timedelta(days=1)).replace(day=1)
        company_domain = [('company_id', 'in', self.env.companies.ids)]

        def _validated(pickup_domain):
            return self.search(
                company_domain
                + [('state', '=', 'validated'),
                   ('validated_at', '>=', pickup_domain[0]),
                   ('validated_at', '<', pickup_domain[1])])

        def _month_dt(day):
            return datetime.combine(day, time.min)

        current = _validated((_month_dt(month_start),
                              _month_dt(next_month)))
        previous = _validated((_month_dt(prev_month),
                               _month_dt(month_start)))
        litres_current = sum(current.mapped('total_validated_litres'))
        litres_previous = sum(previous.mapped('total_validated_litres'))
        delta_pct = (
            (litres_current - litres_previous) / litres_previous * 100.0
            if litres_previous > 0 else 0.0)
        buy_litres = litres_current
        avg_buy = (
            round(sum(current.mapped('purchase_amount')) / buy_litres, 4)
            if buy_litres > 0 else 0.0)
        sales = self.env['uco.refiner.sale'].search(
            company_domain
            + [('state', '=', 'confirmed'),
               ('sale_date', '>=', month_start),
               ('sale_date', '<', next_month)])
        sell_qty = sum(sales.mapped('quantity_litres'))
        avg_sell = (
            round(sum(sales.mapped('amount')) / sell_qty, 4)
            if sell_qty > 0 else 0.0)
        margin = (
            round(avg_sell - avg_buy, 4)
            if buy_litres > 0 and sell_qty > 0 else 0.0)
        tanks = self.env['uco.depot.tank'].search(company_domain)
        return {
            'month_key': today.strftime('%Y-%m'),
            'total_litres_month': float(litres_current),
            'total_litres_prev_month': float(litres_previous),
            'litres_delta_pct': float(delta_pct),
            'pickups_today_count': self.search_count(
                company_domain
                + [('state', 'in', ('planned', 'collected')),
                   ('scheduled_date', '=', today)]),
            'pickups_today_validated_count': self.search_count(
                company_domain
                + [('state', '=', 'validated'),
                   ('scheduled_date', '=', today)]),
            'containers_full_over_48h_count': len(
                self._full_container_ids(today)),
            'contamination_refusals_month_count':
                self.env['uco.pickup.line'].search_count([
                    ('company_id', 'in', self.env.companies.ids),
                    ('quality_code', '=', 'water_waste'),
                    ('pickup_id.state', '=', 'validated'),
                    ('pickup_id.validated_at', '>=',
                     _month_dt(month_start)),
                    ('pickup_id.validated_at', '<',
                     _month_dt(next_month)),
                ]),
            'total_tank_stock_litres': float(sum(
                tanks.mapped('current_stock_litres'))),
            'contracts_expiring_30d_count':
                self.env['uco.contract'].search_count(
                    company_domain
                    + [('state', '=', 'active'),
                       ('end_date', '>=', today),
                       ('end_date', '<=', today + timedelta(days=30))]),
            'avg_buy_price_per_litre_month': float(avg_buy),
            'avg_sell_price_per_litre_month': float(avg_sell),
            'margin_per_litre_month': float(margin),
        }

    # ------------------------------------------------------------------
    # Crons quotidiens (§9) — idempotents, aucun paramètre de config
    # ------------------------------------------------------------------
    @api.model
    def cron_generate_planned_pickups(self):
        """Crée les enlèvements planifiés du jour des contrats actifs."""
        today = fields.Date.context_today(self)
        contracts = self.env['uco.contract'].search([
            ('state', '=', 'active'),
            ('start_date', '<=', today),
            ('end_date', '>=', today),
            ('company_id', 'in', self.env.companies.ids),
        ], order='id')
        due = []
        for contract in contracts:
            if contract.frequency == 'weekly':
                is_due = WEEKDAY_ORDER.get(
                    contract.weekday) == today.weekday()
            elif contract.frequency == 'biweekly':
                weeks = (today - contract.start_date).days // 7
                is_due = (
                    WEEKDAY_ORDER.get(contract.weekday)
                    == today.weekday() and weeks % 2 == 0)
            else:  # monthly
                is_due = today.day == (contract.day_of_month or 1)
            if is_due:
                due.append(contract)
        if not due:
            return 0
        existing = self.with_context(active_test=False).search([
            ('contract_id', 'in', [contract.id for contract in due]),
            ('scheduled_date', '=', today),
        ])
        done_ids = set(existing.mapped('contract_id').ids)
        vals_list = [{
            'contract_id': contract.id,
            'company_id': contract.company_id.id,
            'scheduled_date': today,
            'driver_id': (contract.driver_id.id
                          or self.env.user.id),
            'depot_tank_id': contract.default_tank_id.id or False,
        } for contract in due if contract.id not in done_ids]
        created = self.create(vals_list) if vals_list else self.browse()
        return len(created)

    @api.model
    def cron_alert_full_containers_over_48h(self):
        """Activité par contenant plein depuis plus de 48 h (§9.2)."""
        today = fields.Date.context_today(self)
        container_ids = self._full_container_ids(today)
        if not container_ids:
            return 0
        containers = self.env['uco.container'].browse(
            sorted(container_ids))
        created = 0
        for container in containers:
            contract = container.contract_id
            user = contract.driver_id if contract else False
            if schedule_open_activity(
                    container, FULL_ALERT_SUMMARY, today,
                    user_id=user.id if user and user.active
                    else self.env.user.id,
                    note=_(
                        'Contenant %(code)s plein chez '
                        '%(partner)s (contrat %(contract)s) depuis '
                        'plus de 48 h : enlèvement à vérifier.',
                        code=container.code,
                        partner=contract.partner_id.name or '-',
                        contract=contract.name or '-')):
                created += 1
        return created

    @api.model
    def cron_alert_contracts_expiring_soon(self):
        """Activité par contrat actif échéant ≤ 30 jours (§9.3)."""
        today = fields.Date.context_today(self)
        contracts = self.env['uco.contract'].search([
            ('state', '=', 'active'),
            ('end_date', '>=', today),
            ('end_date', '<=', today + timedelta(days=30)),
            ('company_id', 'in', self.env.companies.ids),
        ], order='id')
        created = 0
        for contract in contracts:
            user = contract.driver_id
            if schedule_open_activity(
                    contract, EXPIRING_ALERT_SUMMARY, contract.end_date,
                    user_id=user.id if user and user.active
                    else self.env.user.id,
                    note=_(
                        'Le contrat %(name)s de %(partner)s se '
                        'termine le %(end)s (moins de 30 jours).',
                        name=contract.name,
                        partner=contract.partner_id.name or '-',
                        end=contract.end_date)):
                created += 1
        return created

# -*- coding: utf-8 -*-
"""Contrats de saison — ``hl.contract`` : workflow, jalons, crons, dashboard.

La confirmation génère, dans la même transaction, les visites de saison
(pose et/ou démontage selon la formule) et les brouillons de jalons
(acompte dû à la confirmation, solde dû à la date cible de pose),
de manière idempotente via ``deposit_invoice_id``/``balance_invoice_id``
et la garde interne anti-doublon de ``_generate_season_visits``.
"""

from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .hl_utils import (
    assign_sequences,
    check_access_guard,
    check_code_uniqueness,
)

MANAGER_GROUP = 'holiday_lighting_manager.group_holiday_lighting_manager'

# Seuils des crons quotidiens (§17) : constantes Python, aucun seuil
# stocké en base (aucun paramètre de configuration dans le module).
RENEWAL_ALERT_DAYS = 60
INSTALL_WINDOW_ALERT_DAYS = 14


class HlContract(models.Model):
    _name = 'hl.contract'
    _description = 'Contrat de saison — décorations lumineuses'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'season_year desc, id desc'
    _rec_name = 'name'

    name = fields.Char(required=True, default=False)
    property_id = fields.Many2one(
        'hl.property', required=True, ondelete='restrict', index=True,
        check_company=True, string='Propriété')
    partner_id = fields.Many2one(
        'res.partner', related='property_id.partner_id', store=True,
        readonly=True, string='Client facturé')
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        index=True, ondelete='restrict')
    user_id = fields.Many2one(
        'res.users', default=lambda self: self.env.user,
        ondelete='set null', string='Responsable')
    season_year = fields.Integer(
        required=True, default=lambda self: fields.Date.today().year,
        string='Année de saison')
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('confirmed', 'Confirmé'),
        ('in_progress', 'En cours'),
        ('completed', 'Terminé'),
        ('cancelled', 'Annulé'),
    ], required=True, default='draft', tracking=True, string='État')
    include_installation = fields.Boolean(
        default=True, string='Pose incluse')
    include_maintenance = fields.Boolean(
        default=True, string='Entretien-dépannage inclus')
    include_removal = fields.Boolean(
        default=True, string='Démontage inclus')
    include_storage = fields.Boolean(
        default=True, string='Stockage des biens client inclus')
    install_target_date = fields.Date(string='Date cible de pose')
    removal_target_date = fields.Date(string='Date cible de démontage')
    season_end_date = fields.Date(string='Fin de saison déclarée')
    effective_season_end = fields.Date(
        compute='_compute_effective_season_end', store=True,
        string='Fin de saison effective')
    install_plan_id = fields.Many2one(
        'hl.install_plan', ondelete='set null', string="Plan d'installation",
        domain="[('property_id', '=', property_id), ('state', '!=', 'archived')]",
        check_company=True)
    auto_renew = fields.Boolean(
        default=False, string='Renouvellement automatique souhaité')
    product_id = fields.Many2one(
        'product.product', ondelete='restrict', string='Produit facturé')
    total_amount = fields.Monetary(
        required=True, default=0.0, currency_field='currency_id',
        groups=MANAGER_GROUP, string='Total du contrat')
    deposit_percent = fields.Float(
        digits=(16, 2), default=30.0, groups=MANAGER_GROUP,
        string='Pourcentage d’acompte')
    deposit_amount = fields.Monetary(
        compute='_compute_milestone_amounts', store=True,
        currency_field='currency_id', groups=MANAGER_GROUP,
        string='Montant de l’acompte')
    balance_amount = fields.Monetary(
        compute='_compute_milestone_amounts', store=True,
        currency_field='currency_id', groups=MANAGER_GROUP,
        string='Montant du solde')
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', string='Devise')
    deposit_invoice_id = fields.Many2one(
        'account.move', ondelete='set null', readonly=True,
        groups=MANAGER_GROUP, string='Facture d’acompte')
    balance_invoice_id = fields.Many2one(
        'account.move', ondelete='set null', readonly=True,
        groups=MANAGER_GROUP, string='Facture de solde')
    visit_ids = fields.One2many('hl.visit', 'contract_id', string='Visites')
    visit_count = fields.Integer(
        compute='_compute_visit_count', store=True, string='Visites')
    storage_move_ids = fields.One2many(
        'hl.storage_move', 'contract_id', string='Mouvements de stockage')
    missing_box_count = fields.Integer(
        compute='_compute_missing_box_count', string='Cartons manquants')
    storage_complete = fields.Boolean(
        default=False, string='Stockage complet')
    storage_complete_by_id = fields.Many2one(
        'res.users', ondelete='set null', string='Stockage complet par')
    storage_complete_at = fields.Datetime(string='Stockage complet le')
    discrepancy_reason = fields.Text(string='Motif d’écart de stockage')
    notes = fields.Text()
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('hl_contract_name_company_unique',
         'UNIQUE(name, company_id)',
         'Le nom de contrat existe déjà pour cette société.'),
        ('hl_contract_deposit_percent_range',
         'CHECK(deposit_percent >= 0 AND deposit_percent <= 100)',
         'Le pourcentage d’acompte doit être compris entre 0 et 100.'),
        ('hl_contract_season_year_range',
         'CHECK(season_year >= 1900 AND season_year <= 2200)',
         'L’année de saison doit être comprise entre 1900 et 2200.'),
    ]

    # ------------------------------------------------------------------
    # Gardes internes (droit d'action par groupe, en plus des ACL)
    # ------------------------------------------------------------------
    def _check_manager(self):
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(_(
                'Cette action est réservée au groupe '
                '« Décorations lumineuses — Manager ».'))

    # ------------------------------------------------------------------
    # Création : séquence, garde d'unicité et contrôles de plage
    # AVANT super().create() (le SQL CHECK/UNIQUE s'exécuterait sinon
    # avant @api.constrains).
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        assign_sequences(self.env, vals_list, 'name', 'hl.contract')
        check_code_uniqueness(self.env, 'hl.contract', 'name', vals_list)
        # Cohérence plan ↔ propriété en pré-création (batch).
        plan_ids = {
            vals['install_plan_id'] for vals in vals_list
            if vals.get('install_plan_id')
        }
        plans = self.env['hl.install_plan'].browse(sorted(plan_ids))
        plan_by_id = {plan.id: plan for plan in plans}
        for vals in vals_list:
            percent = vals.get('deposit_percent')
            if percent is not None and not 0 <= percent <= 100:
                raise ValidationError(_(
                    'Le pourcentage d’acompte doit être compris entre '
                    '0 et 100.'))
            year = vals.get('season_year')
            if year is not None and not 1900 <= year <= 2200:
                raise ValidationError(_(
                    'L’année de saison doit être comprise entre 1900 '
                    'et 2200.'))
            install_date = vals.get('install_target_date')
            removal_date = vals.get('removal_target_date')
            if install_date and removal_date and removal_date < install_date:
                raise ValidationError(_(
                    'La date cible de démontage est antérieure à la '
                    'date cible de pose.'))
            plan = plan_by_id.get(vals.get('install_plan_id') or False)
            if plan and vals.get('property_id'):
                if plan.property_id.id != vals['property_id']:
                    raise ValidationError(_(
                        'Le plan référencé n’appartient pas à la '
                        'propriété du contrat.'))
                if plan.state == 'archived':
                    raise ValidationError(_(
                        'Le plan référencé est archivé et ne peut pas '
                        'être utilisé sur un contrat.'))
        return super().create(vals_list)

    @api.constrains('deposit_percent', 'season_year',
                    'install_target_date', 'removal_target_date',
                    'install_plan_id', 'property_id')
    def _check_contract_values(self):
        for record in self:
            if not 0 <= (record.deposit_percent or 0) <= 100:
                raise ValidationError(_(
                    'Le pourcentage d’acompte doit être compris entre '
                    '0 et 100.'))
            if not 1900 <= (record.season_year or 0) <= 2200:
                raise ValidationError(_(
                    'L’année de saison doit être comprise entre 1900 '
                    'et 2200.'))
            if (record.install_target_date and record.removal_target_date
                    and record.removal_target_date < record.install_target_date):
                raise ValidationError(_(
                    'La date cible de démontage est antérieure à la '
                    'date cible de pose.'))
            plan = record.install_plan_id
            if plan:
                if plan.property_id.id != record.property_id.id:
                    raise ValidationError(_(
                        'Le plan référencé n’appartient pas à la '
                        'propriété du contrat.'))
                if plan.state == 'archived':
                    raise ValidationError(_(
                        'Le plan référencé est archivé et ne peut pas '
                        'être utilisé sur un contrat.'))

    # Gel commercial après confirmation (§13.5) : les champs de la formule
    # et des montants ne sont plus modifiables hors brouillon.
    _FROZEN_FIELDS = frozenset({
        'property_id', 'season_year', 'include_installation',
        'include_maintenance', 'include_removal', 'include_storage',
        'install_target_date', 'removal_target_date', 'season_end_date',
        'total_amount', 'deposit_percent', 'product_id',
    })

    def write(self, vals):
        check_access_guard(self, 'write')
        frozen = self._FROZEN_FIELDS.intersection(vals)
        if frozen:
            for record in self:
                if record.state != 'draft':
                    raise ValidationError(_(
                        'Le contrat « %(name)s » est confirmé : les '
                        'champs %(fields)s sont figés (formule, dates '
                        'cibles et montants).', name=record.name,
                        fields=', '.join(sorted(frozen))))
        return super().write(vals)

    def unlink(self):
        check_access_guard(self, 'unlink')
        for record in self:
            if record.state not in ('draft', 'cancelled'):
                raise ValidationError(_(
                    'Seul un contrat brouillon ou annulé peut être '
                    'supprimé (« %(name)s »).', name=record.name))
            if record.visit_ids or record.storage_move_ids:
                raise ValidationError(_(
                    'Le contrat « %(name)s » a des visites ou des '
                    'mouvements : il ne peut pas être supprimé.',
                    name=record.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Computes stockés
    # ------------------------------------------------------------------
    @api.depends('season_end_date', 'removal_target_date')
    def _compute_effective_season_end(self):
        for record in self:
            record.effective_season_end = (
                record.season_end_date or record.removal_target_date or False)

    @api.depends('total_amount', 'deposit_percent')
    def _compute_milestone_amounts(self):
        for record in self:
            total = record.total_amount or 0.0
            percent = record.deposit_percent or 0.0
            record.deposit_amount = total * percent / 100.0
            record.balance_amount = total - record.deposit_amount

    @api.depends('visit_ids')
    def _compute_visit_count(self):
        for record in self:
            record.visit_count = len(record.visit_ids)

    @api.depends('visit_ids.box_ids', 'visit_ids.state',
                 'storage_move_ids', 'storage_move_ids.box_id',
                 'storage_move_ids.move_type', 'storage_move_ids.move_date')
    def _compute_missing_box_count(self):
        # Affichage uniquement, jamais filtré (compute non stocké).
        for record in self:
            record.missing_box_count = len(record._get_missing_boxes())

    # ------------------------------------------------------------------
    # Cartons manquants (§14.3)
    # ------------------------------------------------------------------
    def _get_missing_boxes(self):
        """Cartons attendus sur ce contrat et jamais rentrés.

        Base 1 : s'il existe des visites de démontage clôturées, les
        attendus sont l'union de leurs cartons et les reçus les cartons
        ayant un mouvement d'entrée du contrat (quelle que soit la
        visite : absorbe le carton « retrouvé » rentré ensuite en manuel).
        Base 2 : sinon, cartons sortis du contrat dont le dernier
        mouvement du contrat est une sortie.
        """
        self.ensure_one()
        moves = self.storage_move_ids
        done_removals = self.visit_ids.filtered(
            lambda visit: visit.visit_type == 'removal'
            and visit.state == 'done')
        if done_removals:
            expected_ids = set()
            for visit in done_removals:
                expected_ids.update(visit.box_ids.ids)
            received_ids = {
                move.box_id.id for move in moves if move.move_type == 'in'}
            missing_ids = expected_ids - received_ids
        else:
            missing_ids = set()
            out_box_ids = {
                move.box_id.id for move in moves if move.move_type == 'out'}
            for box_id in out_box_ids:
                box_moves = moves.filtered(
                    lambda move, bid=box_id: move.box_id.id == bid)
                last_move = max(
                    box_moves,
                    key=lambda move: (move.move_date or datetime.min, move.id))
                if last_move.move_type == 'out':
                    missing_ids.add(box_id)
        if not missing_ids:
            return self.env['hl.client_box']
        # active_test=False : un carton archivé après une visite clôturée
        # reste compté dans l'écart (§14.3, point 3).
        boxes = self.env['hl.client_box'].with_context(
            active_test=False).browse(sorted(missing_ids))
        return boxes.exists()

    # ------------------------------------------------------------------
    # Confirmation : génération des visites et des jalons
    # ------------------------------------------------------------------
    def _get_sale_journal(self):
        self.ensure_one()
        return self.env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', self.company_id.id),
        ], limit=1, order='id')

    def action_confirm(self):
        self._check_manager()
        for record in self:
            if record.state != 'draft':
                raise UserError(_(
                    'Seul un contrat brouillon peut être confirmé '
                    '(« %(name)s »).', name=record.name))
            if not record.product_id:
                raise UserError(_(
                    'Le contrat « %(name)s » n’a pas de produit facturé : '
                    'renseignez-le avant de confirmer.', name=record.name))
            if (record.total_amount or 0) <= 0:
                raise UserError(_(
                    'Le total du contrat « %(name)s » doit être '
                    'supérieur à zéro pour confirmer.', name=record.name))
            if record.include_installation and not record.install_target_date:
                raise UserError(_(
                    'La formule inclut la pose : la date cible de pose '
                    'est requise pour confirmer le contrat « %(name)s ».',
                    name=record.name))
            if record.include_removal and not record.removal_target_date:
                raise UserError(_(
                    'La formule inclut le démontage : la date cible de '
                    'démontage est requise pour confirmer le contrat '
                    '« %(name)s ».', name=record.name))
            if (record.install_target_date and record.removal_target_date
                    and record.removal_target_date < record.install_target_date):
                raise UserError(_(
                    'La date cible de démontage est antérieure à la '
                    'date cible de pose.'))
            plan = record.install_plan_id
            if plan:
                if plan.property_id.id != record.property_id.id:
                    raise UserError(_(
                        'Le plan référencé n’appartient pas à la '
                        'propriété du contrat.'))
                if plan.state == 'archived':
                    raise UserError(_(
                        'Le plan référencé est archivé et ne peut pas '
                        'être utilisé sur un contrat.'))
            # Le journal de vente est vérifié AVANT toute création (§14.1).
            if not record._get_sale_journal():
                raise UserError(_(
                    'Aucun journal de vente pour la société '
                    '« %(company)s » : créez-en un avant de confirmer '
                    'le contrat.', company=record.company_id.name))
            record.write({'state': 'confirmed'})
            record._generate_season_visits()
            record._create_milestone_invoices()
        return True

    def _generate_season_visits(self):
        """Créé exactement les visites structurelles de la saison (§14.1).

        Garde d'idempotence interne : aucune création si une visite du
        même type non annulée existe déjà pour ce contrat.
        """
        self.ensure_one()
        Box = self.env['hl.client_box']
        if self.include_installation and not self.visit_ids.filtered(
                lambda visit: visit.visit_type == 'installation'
                and visit.state != 'cancelled'):
            boxes = Box.search([
                ('property_id', '=', self.property_id.id),
                ('box_state', '=', 'in_storage'),
            ], order='code, id')
            self.env['hl.visit'].create({
                'contract_id': self.id,
                'company_id': self.company_id.id,
                'visit_type': 'installation',
                'date_planned': datetime.combine(
                    self.install_target_date, time(9, 0)),
                'box_ids': [fields.Command.set(boxes.ids)],
            })
        if self.include_removal and not self.visit_ids.filtered(
                lambda visit: visit.visit_type == 'removal'
                and visit.state != 'cancelled'):
            boxes = Box.search([
                ('property_id', '=', self.property_id.id),
            ], order='code, id')
            self.env['hl.visit'].create({
                'contract_id': self.id,
                'company_id': self.company_id.id,
                'visit_type': 'removal',
                'date_planned': datetime.combine(
                    self.removal_target_date, time(9, 0)),
                'box_ids': [fields.Command.set(boxes.ids)],
            })

    def _get_milestone_account(self):
        """Compte de revenu des lignes de jalons (produit, sinon société)."""
        self.ensure_one()
        product = self.product_id
        account = False
        if product and 'property_account_income_id' in product._fields:
            account = product.property_account_income_id
        if not account and product and product.product_tmpl_id:
            template = product.product_tmpl_id
            if 'property_account_income_id' in template._fields:
                account = template.property_account_income_id
        if not account:
            account = self.env['account.account'].search([
                ('company_ids', 'in', [self.company_id.id]),
                ('account_type', '=', 'income'),
            ], limit=1, order='id')
        return account

    def _create_milestone_invoices(self):
        """Brouillons jalons : acompte à la confirmation, solde à la pose.

        Idempotence par ``deposit_invoice_id``/``balance_invoice_id`` :
        un jalon déjà lié n'est jamais recréé, un montant nul ne crée
        aucun brouillon. Aucune facture en ``sudo()`` : l'utilisateur qui
        confirme doit pouvoir créer des brouillons selon ses ACL
        comptables (§16).
        """
        self.ensure_one()
        journal = self._get_sale_journal()
        if not journal:
            raise UserError(_(
                'Aucun journal de vente pour la société '
                '« %(company)s ».', company=self.company_id.name))
        account = self._get_milestone_account()
        today = fields.Date.today()
        percent_label = '%g' % (self.deposit_percent or 0.0)
        if self.deposit_amount > 0 and not self.deposit_invoice_id:
            line_vals = {
                'product_id': self.product_id.id,
                'name': _(
                    'Acompte %(percent)s %% — Contrat %(contract)s '
                    '(%(property)s)',
                    percent=percent_label, contract=self.name,
                    property=self.property_id.name),
                'quantity': 1.0,
                'price_unit': self.deposit_amount,
            }
            if account:
                line_vals['account_id'] = account.id
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': self.partner_id.id,
                'company_id': self.company_id.id,
                'journal_id': journal.id,
                'invoice_date': today,
                'invoice_date_due': today,
                'invoice_line_ids': [fields.Command.create(line_vals)],
            })
            self.write({'deposit_invoice_id': move.id})
        if self.balance_amount > 0 and not self.balance_invoice_id:
            line_vals = {
                'product_id': self.product_id.id,
                'name': _(
                    'Solde (pose) — Contrat %(contract)s (%(property)s)',
                    contract=self.name, property=self.property_id.name),
                'quantity': 1.0,
                'price_unit': self.balance_amount,
            }
            if account:
                line_vals['account_id'] = account.id
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': self.partner_id.id,
                'company_id': self.company_id.id,
                'journal_id': journal.id,
                'invoice_date': today,
                'invoice_date_due': (
                    self.install_target_date or today),
                'invoice_line_ids': [fields.Command.create(line_vals)],
            })
            self.write({'balance_invoice_id': move.id})

    def action_cancel(self):
        for record in self:
            if record.state not in ('draft', 'confirmed'):
                raise UserError(_(
                    'Seul un contrat brouillon ou confirmé peut être '
                    'annulé (« %(name)s »).', name=record.name))
            if record.visit_ids.filtered(lambda visit: visit.state == 'done'):
                raise UserError(_(
                    'Le contrat « %(name)s » a une visite clôturée : '
                    'il ne peut pas être annulé.', name=record.name))
            planned = record.visit_ids.filtered(
                lambda visit: visit.state == 'planned')
            if planned:
                planned.write({'state': 'cancelled'})
            # Les brouillons jalons déjà créés ne sont ni supprimés ni
            # annulés par le module : annulation comptable dans la facture.
            record.write({'state': 'cancelled'})
        return True

    def action_complete(self):
        self._check_manager()
        for record in self:
            if record.state not in ('confirmed', 'in_progress'):
                raise UserError(_(
                    'Seul un contrat confirmé ou en cours peut être '
                    'terminé (« %(name)s »).', name=record.name))
            missing = []
            if record.include_removal and not record.visit_ids.filtered(
                    lambda visit: visit.visit_type == 'removal'
                    and visit.state == 'done'):
                missing.append(_('visite de démontage non clôturée'))
            if record.include_storage and not record.storage_complete:
                missing.append(_('stockage non marqué complet'))
            if record.visit_ids.filtered(
                    lambda visit: visit.visit_type == 'corrective'
                    and visit.state == 'planned'):
                missing.append(_('visite de dépannage encore planifiée'))
            if missing:
                raise UserError(_(
                    'Le contrat « %(name)s » ne peut pas être terminé : '
                    '%(missing)s.', name=record.name,
                    missing=', '.join(missing)))
            record.write({'state': 'completed'})
        return True

    # ------------------------------------------------------------------
    # Stockage complet (gate dure §14.3)
    # ------------------------------------------------------------------
    def action_mark_storage_complete(self):
        self._check_manager()
        self.ensure_one()
        # Idempotence : un stockage déjà marqué complet ne se « dé-complète »
        # jamais, quel que soit l'état courant des cartons.
        if self.storage_complete:
            return True
        if self.state not in ('confirmed', 'in_progress', 'completed'):
            raise UserError(_(
                'Le stockage ne peut être marqué complet que sur un '
                'contrat confirmé, en cours ou terminé.'))
        if self.include_removal and not self.visit_ids.filtered(
                lambda visit: visit.visit_type == 'removal'
                and visit.state == 'done'):
            raise UserError(_(
                'Aucune visite de démontage clôturée sur le contrat '
                '« %(name)s » : le stockage ne peut pas être marqué '
                'complet.', name=self.name))
        missing_boxes = self._get_missing_boxes()
        motif = (self.discrepancy_reason or '').strip()
        if not motif:
            done_removals = self.visit_ids.filtered(
                lambda visit: visit.visit_type == 'removal'
                and visit.state == 'done')
            for visit in done_removals:
                if (visit.discrepancy_reason or '').strip():
                    motif = (visit.discrepancy_reason or '').strip()
                    break
        if missing_boxes and not motif:
            codes = ', '.join(missing_boxes.mapped('code'))
            raise ValidationError(_(
                'Cartons manquants : %(codes)s — saisissez un motif '
                'd’écart sur le contrat ou la visite de démontage avant '
                'de marquer le stockage complet.', codes=codes))
        vals = {
            'storage_complete': True,
            'storage_complete_by_id': self.env.user.id,
            'storage_complete_at': fields.Datetime.now(),
        }
        if motif and not (self.discrepancy_reason or '').strip():
            vals['discrepancy_reason'] = motif
        self.write(vals)
        return True

    # ------------------------------------------------------------------
    # Renouvellement N+1 (§14.4) : jamais automatique (E9)
    # ------------------------------------------------------------------
    @staticmethod
    def _shift_one_year(date_value):
        if not date_value:
            return False
        try:
            return date_value.replace(year=date_value.year + 1)
        except ValueError:
            raise ValidationError(_(
                'La date du %(date)s tombe un 29 février : le '
                'renouvellement ne peut pas la décaler d’un an '
                'automatiquement, saisissez les dates manuellement.',
                date=date_value))

    def action_create_renewal(self):
        self._check_manager()
        self.ensure_one()
        if self.state not in ('confirmed', 'in_progress', 'completed'):
            raise UserError(_(
                'Le renouvellement ne peut être créé qu’à partir d’un '
                'contrat confirmé, en cours ou terminé.'))
        existing = self.env['hl.contract'].search([
            ('property_id', '=', self.property_id.id),
            ('season_year', '=', self.season_year + 1),
            ('company_id', '=', self.company_id.id),
        ], limit=1, order='id')
        if existing:
            renewal = existing
        else:
            renewal = self.env['hl.contract'].create({
                'company_id': self.company_id.id,
                'property_id': self.property_id.id,
                'install_plan_id': self.install_plan_id.id or False,
                'season_year': self.season_year + 1,
                'include_installation': self.include_installation,
                'include_maintenance': self.include_maintenance,
                'include_removal': self.include_removal,
                'include_storage': self.include_storage,
                'total_amount': self.total_amount,
                'deposit_percent': self.deposit_percent,
                'product_id': self.product_id.id or False,
                'auto_renew': False,
                'install_target_date': self._shift_one_year(
                    self.install_target_date),
                'removal_target_date': self._shift_one_year(
                    self.removal_target_date),
                'season_end_date': self._shift_one_year(
                    self.season_end_date),
            })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Contrat renouvelé'),
            'res_model': 'hl.contract',
            'res_id': renewal.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    # ------------------------------------------------------------------
    # Activités des crons (§17) : anti-doublon sur le résumé exact
    # ------------------------------------------------------------------
    def _get_followup_user(self):
        self.ensure_one()
        user = self.user_id
        if user and user.active:
            return user
        return self.env.user

    def _has_open_activity(self, summary):
        self.ensure_one()
        return bool(self.env['mail.activity'].search([
            ('res_model', '=', self._name),
            ('res_id', '=', self.id),
            ('summary', '=', summary),
            ('date_done', '=', False),
        ], limit=1))

    def _schedule_activity(self, summary, date_deadline):
        """Crée l'activité d'alerte si le marqueur exact est absent."""
        self.ensure_one()
        if self._has_open_activity(summary):
            return False
        activity_type = self.env.ref(
            'mail.mail_activity_data_todo', raise_if_not_found=False)
        if activity_type:
            # activity_schedule accepte l'xmlid du type en premier argument.
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                date_deadline=date_deadline,
                summary=summary,
                user_id=self._get_followup_user().id,
            )
            return True
        fallback_type = self.env['mail.activity.type'].search(
            [], limit=1, order='id')
        if not fallback_type:
            return False
        self.activity_schedule(
            fallback_type.id,
            date_deadline=date_deadline,
            summary=summary,
            user_id=self._get_followup_user().id,
        )
        return True

    @api.model
    def _cron_renewal_reminder(self):
        today = fields.Date.today()
        contracts = self.search([
            ('auto_renew', '=', True),
            ('state', 'in', ('confirmed', 'in_progress', 'completed')),
            ('effective_season_end', '>=', today),
            ('effective_season_end', '<=', today + timedelta(
                days=RENEWAL_ALERT_DAYS)),
        ])
        for contract in contracts:
            summary = _(
                '[Renouvellement J-%(days)s] %(name)s — fin de saison '
                '%(date)s',
                days=RENEWAL_ALERT_DAYS, name=contract.name,
                date=contract.effective_season_end)
            deadline = max(
                today,
                contract.effective_season_end - timedelta(
                    days=RENEWAL_ALERT_DAYS))
            contract._schedule_activity(summary, deadline)
        return True

    @api.model
    def _cron_install_window_confirmation(self):
        today = fields.Date.today()
        contracts = self.search([
            ('state', 'in', ('confirmed', 'in_progress')),
            ('include_installation', '=', True),
            ('install_target_date', '>=', today),
            ('install_target_date', '<=', today + timedelta(
                days=INSTALL_WINDOW_ALERT_DAYS)),
        ])
        for contract in contracts:
            if contract.visit_ids.filtered(
                    lambda visit: visit.visit_type == 'installation'
                    and visit.state == 'done'):
                continue
            summary = _(
                '[Fenêtre installation J-%(days)s] %(name)s — %(date)s',
                days=INSTALL_WINDOW_ALERT_DAYS, name=contract.name,
                date=contract.install_target_date)
            deadline = max(
                today,
                contract.install_target_date - timedelta(
                    days=INSTALL_WINDOW_ALERT_DAYS))
            contract._schedule_activity(summary, deadline)
        return True

    # ------------------------------------------------------------------
    # Dashboard (§18) : exactement 15 clés racine, ORM uniquement
    # ------------------------------------------------------------------
    @api.model
    def get_dashboard_data(self):
        company = self.env.company
        now = fields.Datetime.now()
        today = fields.Date.today()
        Visit = self.env['hl.visit']
        Box = self.env['hl.client_box']
        Move = self.env['account.move']

        def visit_item(visit):
            return {
                'visit_id': visit.id,
                'name': visit.name or '',
                'property_name': visit.property_id.name or '',
                'partner_name': visit.partner_id.name or '',
                'date_planned': fields.Datetime.to_string(
                    visit.date_planned) if visit.date_planned else '',
                'team_names': visit.team_ids.mapped('name'),
            }

        install_domain = [
            ('company_id', '=', company.id),
            ('visit_type', '=', 'installation'),
            ('state', '=', 'planned'),
            ('date_planned', '>=', now),
            ('date_planned', '<=', now + timedelta(days=7)),
        ]
        installs = Visit.search(install_domain, order='date_planned, id')
        corrective_domain = [
            ('company_id', '=', company.id),
            ('visit_type', '=', 'corrective'),
            ('state', '=', 'planned'),
        ]
        correctives = Visit.search(
            corrective_domain, order='date_planned, id')

        boxes = Box.search([('company_id', '=', company.id)])
        by_partner = {}
        for box in boxes:
            partner = box.partner_id
            entry = by_partner.setdefault(partner.id, {
                'partner_id': partner.id,
                'partner_name': partner.name or '',
                'boxes_in_storage': 0,
                'boxes_at_customer': 0,
            })
            if box.box_state == 'in_storage':
                entry['boxes_in_storage'] += 1
            elif box.box_state == 'at_customer':
                entry['boxes_at_customer'] += 1
        boxes_by_partner = sorted(
            by_partner.values(),
            key=lambda entry: (entry['partner_name'], entry['partner_id']))

        renew_domain = [
            ('company_id', '=', company.id),
            ('state', 'in', ('confirmed', 'in_progress', 'completed')),
            ('effective_season_end', '>=', today),
            ('effective_season_end', '<=', today + timedelta(
                days=RENEWAL_ALERT_DAYS)),
        ]
        renewals = self.search(renew_domain, order='effective_season_end, id')

        season_contracts = self.search([
            ('company_id', '=', company.id),
            ('state', 'in', ('confirmed', 'in_progress')),
        ])
        invoice_ids = set()
        for contract in season_contracts:
            if contract.deposit_invoice_id:
                invoice_ids.add(contract.deposit_invoice_id.id)
            if contract.balance_invoice_id:
                invoice_ids.add(contract.balance_invoice_id.id)
        draft_invoices = Move.search([
            ('id', 'in', sorted(invoice_ids)),
            ('state', '=', 'draft'),
        ]) if invoice_ids else Move

        by_state = {}
        for state_key in ('draft', 'confirmed', 'in_progress',
                          'completed', 'cancelled'):
            by_state[state_key] = self.search_count([
                ('company_id', '=', company.id),
                ('state', '=', state_key),
            ])

        return {
            'company_id': company.id,
            'company_name': company.name or '',
            'generated_at': fields.Datetime.to_string(now),
            'installations_planned_next_7_days': len(installs),
            'installation_visits_next_7_days': [
                visit_item(visit) for visit in installs[:20]],
            'corrective_open_count': len(correctives),
            'corrective_open_visits': [
                visit_item(visit) for visit in correctives[:20]],
            'boxes_in_storage_count': sum(
                1 for box in boxes if box.box_state == 'in_storage'),
            'boxes_at_customer_count': sum(
                1 for box in boxes if box.box_state == 'at_customer'),
            'boxes_by_partner': boxes_by_partner,
            'contracts_to_renew_count': len(renewals),
            'contracts_to_renew': [{
                'contract_id': contract.id,
                'name': contract.name or '',
                'property_name': contract.property_id.name or '',
                'partner_name': contract.partner_id.name or '',
                'effective_season_end': fields.Date.to_string(
                    contract.effective_season_end)
                if contract.effective_season_end else '',
                'auto_renew': bool(contract.auto_renew),
            } for contract in renewals[:20]],
            'season_draft_invoices_count': len(draft_invoices),
            'season_draft_invoices_amount': float(round(
                sum(draft_invoices.mapped('amount_total')), 2)),
            'contracts_by_state': by_state,
        }

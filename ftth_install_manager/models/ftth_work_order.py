# -*- coding: utf-8 -*-
from collections import Counter
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .ftth_failure_reason import IMPUTABILITY_SELECTION
from .ftth_utils import (
    check_access_guard, is_manager, missing_message, normalize_ref,
    ref_id, report_missing_labels, require_manager,
    schedule_open_activity,
)

STATE_SELECTION = [
    ('draft', 'Brouillon'),
    ('planned', 'Planifié'),
    ('assigned', 'Assigné'),
    ('in_progress', 'En cours'),
    ('completed', 'Terminé'),
    ('failed', 'Échec'),
    ('validated', 'Validé bureau'),
    ('invoiced', 'Facturé'),
    ('cancelled', 'Annulé'),
]
STATE_LABELS = dict(STATE_SELECTION)
SUCCESS_TERMINAL_STATES = ('completed', 'validated', 'invoiced')
OPEN_STATES = ('planned', 'assigned', 'in_progress')
CRON_SUMMARY = 'FTTH: ordre planifié hier non terminé'


class FtthWorkOrder(models.Model):
    _name = 'ftth.work.order'
    _description = 'Ordre de travail FTTH'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True

    name = fields.Char(
        string='Référence', required=True, readonly=True, copy=False,
        index=True, help='Séquence ftth.work.order (FTTH/… ).')
    operator_ref = fields.Char(
        string='Référence donneur d\'ordre', required=True, index=True,
        copy=False,
        help='Référence opérateur, normalisée strip() à la '
             'création/écriture. Unique par donneur et société.')
    partner_id = fields.Many2one(
        'res.partner', string='Donneur d\'ordre', required=True,
        ondelete='restrict', index=True,
        help='Partenaire donneur d\'ordre facturé à l\'acte.')
    client_partner_id = fields.Many2one(
        'res.partner', string='Client final', required=True,
        ondelete='restrict', index=True,
        help='Abonné chez qui l\'intervention a lieu.')
    installation_address = fields.Text(
        string='Adresse d\'installation', required=True,
        help='Adresse libre figée à l\'import (peut différer de '
             'l\'adresse du partenaire client).')
    act_rate_id = fields.Many2one(
        'ftth.act.rate', string='Grille d\'actes', required=True,
        ondelete='restrict', index=True,
        help='Grille du donneur pour ce type d\'acte (prix et gates).')
    user_id = fields.Many2one(
        'res.users', string='Technicien', ondelete='set null',
        index=True, domain="[('share', '=', False)]",
        help='Technicien assigné, responsable terrain. Seul '
             'critère de visibilité technicien en V1.')
    assistant_user_id = fields.Many2one(
        'res.users', string='Co-technicien', ondelete='set null',
        index=True, domain="[('share', '=', False)]",
        help='Binôme manuel, informatif seulement en V1.')
    responsible_id = fields.Many2one(
        'res.users', string='Responsable bureau', required=True,
        ondelete='restrict', index=True,
        default=lambda self: self.env.user,
        help='Destinataire des activités de relance du cron J+1.')
    planned_datetime = fields.Datetime(
        string='Intervention planifiée le', required=True, index=True)
    scheduled_date = fields.Date(
        string='Date planifiée', compute='_compute_scheduled_date',
        store=True, readonly=True, index=True)
    # Pas required=True sur un related stocké (§4.1).
    date_start = fields.Datetime(
        string='Début', related='planned_datetime', store=True,
        readonly=True, index=True)
    date_stop = fields.Datetime(
        string='Fin', compute='_compute_date_stop', store=True,
        readonly=True, index=True,
        help='date_start + 2 heures (vue calendrier).')
    state = fields.Selection(
        STATE_SELECTION, string='État', required=True, default='draft',
        index=True, copy=False, tracking=True)
    attempt_number = fields.Integer(
        string='Tentative', required=True, default=1, copy=False)
    parent_order_id = fields.Many2one(
        'ftth.work.order', string='Ordre parent (reprise)',
        ondelete='restrict', index=True, copy=False,
        help='Ordre en échec dont celui-ci est la reprise.')
    child_order_ids = fields.One2many(
        'ftth.work.order', 'parent_order_id', string='Reprises liées')
    is_reprise = fields.Boolean(
        string='Reprise', compute='_compute_is_reprise', store=True,
        readonly=True, index=True)
    report_ids = fields.One2many(
        'ftth.installation.report', 'work_order_id',
        string='Rapports d\'installation')
    report_id = fields.Many2one(
        'ftth.installation.report', string='Rapport',
        compute='_compute_report_id', store=True, readonly=True,
        index=True, copy=False,
        help='Premier rapport lié (1–1 en pratique).')
    failure_reason_id = fields.Many2one(
        'ftth.failure.reason', string='Motif d\'échec',
        related='report_id.failure_reason_id', store=True,
        readonly=True, index=True)
    report_imputability = fields.Selection(
        IMPUTABILITY_SELECTION, string='Imputabilité du rapport',
        related='report_id.imputability', store=True, readonly=True,
        index=True)
    billable_amount = fields.Monetary(
        string='Montant facturable attendu',
        compute='_compute_billable_amount', store=True, readonly=True,
        currency_field='currency_id',
        help='Prix de grille attendu (§9.1) ; la ligne validée '
             'fige le montant réel via billed_amount.')
    billed_amount = fields.Monetary(
        string='Montant facturé (ligne réelle)',
        compute='_compute_billed_amount', store=True, readonly=True,
        currency_field='currency_id',
        help='Sous-total de la ligne de facture liée (le bureau '
             'peut ajuster le brouillon avant posting).')
    invoice_move_id = fields.Many2one(
        'account.move', string='Facture brouillon', readonly=True,
        copy=False, ondelete='set null', index=True)
    invoice_line_id = fields.Many2one(
        'account.move.line', string='Ligne facturable', readonly=True,
        copy=False, ondelete='set null', index=True)
    completed_datetime = fields.Datetime(
        string='Terminé le', readonly=True, copy=False)
    completed_date = fields.Date(
        string='Date de complétion', compute='_compute_completed_date',
        store=True, readonly=True, index=True,
        help='Date de completed_datetime (filtre mois des KPI).')
    validated_datetime = fields.Datetime(
        string='Validé le', readonly=True, copy=False)
    invoiced_datetime = fields.Datetime(
        string='Facturé le', readonly=True, copy=False)
    cancellation_reason = fields.Text(string='Motif d\'annulation')
    notes = fields.Text(string='Notes')
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')
    currency_id = fields.Many2one(
        'res.currency', string='Devise',
        related='company_id.currency_id', store=True, readonly=True)

    _sql_constraints = [
        ('ftth_work_order_operator_ref_unique',
         'UNIQUE(partner_id, operator_ref, company_id)',
         'Cette référence donneur d\'ordre existe déjà pour ce '
         'donneur dans cette société.'),
        ('ftth_work_order_invoice_line_unique',
         'UNIQUE(invoice_line_id)',
         'Cette ligne de facture est déjà liée à un ordre FTTH.'),
        ('ftth_work_order_attempt_check',
         'CHECK(attempt_number >= 1)',
         'Le numéro de tentative doit être supérieur ou égal à 1.'),
    ]

    # ------------------------------------------------------------------
    # Computes stockés
    # ------------------------------------------------------------------
    @api.depends('planned_datetime')
    def _compute_scheduled_date(self):
        for order in self:
            order.scheduled_date = order.planned_datetime.date() \
                if order.planned_datetime else False

    @api.depends('date_start')
    def _compute_date_stop(self):
        for order in self:
            order.date_stop = order.date_start + timedelta(hours=2) \
                if order.date_start else False

    @api.depends('parent_order_id')
    def _compute_is_reprise(self):
        for order in self:
            order.is_reprise = bool(order.parent_order_id)

    @api.depends('report_ids', 'report_ids.work_order_id')
    def _compute_report_id(self):
        for order in self:
            # Premier rapport (slicing, jamais de filtered à domaine).
            order.report_id = order.report_ids[:1].id or False

    @api.depends('act_rate_id.unit_price', 'act_rate_id.reprise_price',
                 'parent_order_id', 'parent_order_id.report_imputability')
    def _compute_billable_amount(self):
        for order in self:
            if not order.act_rate_id:
                order.billable_amount = 0.0
            elif not order.parent_order_id:
                order.billable_amount = order.act_rate_id.unit_price or 0.0
            elif order.parent_order_id.report_imputability \
                    in ('operator', 'client'):
                order.billable_amount = \
                    order.act_rate_id.reprise_price or 0.0
            else:
                order.billable_amount = 0.0

    @api.depends('invoice_line_id.price_subtotal')
    def _compute_billed_amount(self):
        for order in self:
            order.billed_amount = \
                order.invoice_line_id.price_subtotal or 0.0

    @api.depends('completed_datetime')
    def _compute_completed_date(self):
        for order in self:
            order.completed_date = order.completed_datetime.date() \
                if order.completed_datetime else False

    # ------------------------------------------------------------------
    # Gardes pré-création (§5.2.1) : strip, unicité référence,
    # cohérence grille/donneur — avant super().
    # ------------------------------------------------------------------
    def _check_operator_ref_uniqueness(self, vals_list):
        seen = {}
        by_company = {}
        for vals in vals_list:
            ref = normalize_ref(vals.get('operator_ref'))
            partner_id = ref_id(vals.get('partner_id'))
            company_id = ref_id(vals.get('company_id')) \
                or self.env.company.id
            if not ref or not partner_id:
                continue
            key = (partner_id, ref, company_id)
            if key in seen:
                raise ValidationError(_(
                    'Référence « %(ref)s » en doublon dans le lot '
                    'de création pour ce donneur d\'ordre.',
                    ref=ref))
            seen[key] = True
            by_company.setdefault(company_id, set()).add((partner_id, ref))
        if by_company:
            existing = self.with_context(active_test=False).search([
                ('company_id', 'in', list(by_company.keys()))])
            for order in existing:
                wanted = by_company.get(
                    order.company_id.id or self.env.company.id)
                if wanted and (order.partner_id.id,
                               normalize_ref(order.operator_ref)) in wanted:
                    raise ValidationError(_(
                        'La référence « %(ref)s » existe déjà pour '
                        'ce donneur d\'ordre dans cette société.',
                        ref=order.operator_ref))

    def _check_create_coherence(self, vals_list):
        rate_ids = {
            ref_id(vals.get('act_rate_id')) for vals in vals_list
            if ref_id(vals.get('act_rate_id'))}
        rate_partner = {}
        if rate_ids:
            for rate in self.env['ftth.act.rate'].browse(sorted(rate_ids)):
                rate_partner[rate.id] = rate.partner_id.id
        for vals in vals_list:
            rate_id = ref_id(vals.get('act_rate_id'))
            partner_id = ref_id(vals.get('partner_id'))
            if rate_id and partner_id:
                expected = rate_partner.get(rate_id)
                if expected and expected != partner_id:
                    raise ValidationError(_(
                        'La grille d\'actes sélectionnée appartient '
                        'à un autre donneur d\'ordre que '
                        'l\'ordre à créer.'))
            own_id = ref_id(vals.get('id'))
            if own_id and ref_id(vals.get('parent_order_id')) == own_id:
                raise ValidationError(_(
                    'Un ordre ne peut pas être sa propre reprise.'))
            attempt = vals.get('attempt_number')
            if attempt is not None and (attempt or 0) < 1:
                raise ValidationError(_(
                    'Le numéro de tentative doit être supérieur '
                    'ou égal à 1.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('operator_ref'):
                vals['operator_ref'] = normalize_ref(
                    vals['operator_ref'])
            if not vals.get('name') or vals.get('name') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'ftth.work.order') or '/'
        self._check_operator_ref_uniqueness(vals_list)
        self._check_create_coherence(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('operator_ref'):
            vals = dict(vals)
            vals['operator_ref'] = normalize_ref(vals['operator_ref'])
        return super().write(vals)

    def unlink(self):
        # (1) Access rights first, business guards second (§5.3 du
        # standard maison : check_access guardé AVANT les gardes).
        check_access_guard(self, 'unlink')
        return super().unlink()

    # ------------------------------------------------------------------
    # Contraintes Python (§5.3)
    # ------------------------------------------------------------------
    @api.constrains('partner_id', 'operator_ref', 'company_id')
    def _check_operator_ref_unique(self):
        for order in self:
            ref = normalize_ref(order.operator_ref)
            if not ref or not order.partner_id:
                continue
            duplicate = self.with_context(active_test=False).search([
                ('partner_id', '=', order.partner_id.id),
                ('operator_ref', '=', ref),
                ('company_id', '=', order.company_id.id),
                ('id', '!=', order.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'La référence « %(ref)s » existe déjà pour ce '
                    'donneur d\'ordre dans cette société.', ref=ref))

    @api.constrains('act_rate_id', 'partner_id')
    def _check_act_rate_partner(self):
        for order in self:
            if order.act_rate_id and order.partner_id \
                    and order.act_rate_id.partner_id != order.partner_id:
                raise ValidationError(_(
                    'La grille d\'actes de l\'ordre %(name)s '
                    'appartient à un autre donneur d\'ordre.',
                    name=order.name))

    @api.constrains('user_id', 'assistant_user_id')
    def _check_assistant_differs(self):
        for order in self:
            if order.user_id and order.assistant_user_id \
                    and order.user_id == order.assistant_user_id:
                raise ValidationError(_(
                    'Le co-technicien de l\'ordre %(name)s ne peut '
                    'pas être le technicien assigné.', name=order.name))

    @api.constrains('parent_order_id')
    def _check_parent_not_self(self):
        for order in self:
            if order.parent_order_id and \
                    order.parent_order_id.id == order.id:
                raise ValidationError(_(
                    'L\'ordre %(name)s ne peut pas être sa propre '
                    'reprise.', name=order.name))

    @api.constrains('attempt_number')
    def _check_attempt_positive(self):
        for order in self:
            if (order.attempt_number or 0) < 1:
                raise ValidationError(_(
                    'Le numéro de tentative de l\'ordre %(name)s '
                    'doit être supérieur ou égal à 1.', name=order.name))

    @api.constrains('state', 'invoice_move_id')
    def _check_invoiced_has_move(self):
        for order in self:
            if order.state == 'invoiced' and not order.invoice_move_id:
                raise ValidationError(_(
                    'L\'ordre %(name)s ne peut pas être « Facturé » '
                    'sans facture liée.', name=order.name))

    @api.constrains('invoice_move_id', 'partner_id')
    def _check_invoice_partner(self):
        for order in self:
            if order.invoice_move_id and order.partner_id \
                    and order.invoice_move_id.partner_id != order.partner_id:
                raise ValidationError(_(
                    'La facture liée à l\'ordre %(name)s n\'est pas '
                    'au donneur d\'ordre de l\'ordre.', name=order.name))

    # ------------------------------------------------------------------
    # Helpers d'accès terrain / bureau (§6)
    # ------------------------------------------------------------------
    def _check_field_actor(self):
        """Technicien assigné ou manager (start, rapport, completion)."""
        self.ensure_one()
        if self.env.user == self.user_id or is_manager(self.env):
            return
        raise UserError(_(
            'Seul le technicien assigné ou un responsable FTTH '
            'peut réaliser cette action sur l\'ordre %(name)s.',
            name=self.name))

    def _open_report_action(self):
        self.ensure_one()
        report = self.report_id
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rapport d\'installation'),
            'res_model': 'ftth.installation.report',
            'res_id': report.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    def _report_missing(self, force_success=False):
        """Manques de complétion relus à frais (invalidate m2m)."""
        self.ensure_one()
        report = self.report_id
        if not report:
            return []
        report.invalidate_recordset(
            ['photo_attachment_ids', 'test_attachment_ids', 'is_complete'])
        return report_missing_labels(
            report, force_success=force_success)

    # ------------------------------------------------------------------
    # Workflow (§6)
    # ------------------------------------------------------------------
    def action_plan(self):
        require_manager(self.env)
        for order in self:
            if order.state != 'draft':
                raise UserError(_(
                    'Seul un ordre brouillon peut être planifié '
                    '(%(name)s est « %(state)s »).',
                    name=order.name,
                    state=STATE_LABELS.get(order.state, order.state)))
            missing = []
            if not order.partner_id:
                missing.append(_('donneur d\'ordre'))
            if not order.client_partner_id:
                missing.append(_('client final'))
            if not normalize_ref(order.installation_address):
                missing.append(_('adresse d\'installation'))
            if not order.act_rate_id:
                missing.append(_('grille d\'actes'))
            if not order.planned_datetime:
                missing.append(_('date planifiée'))
            if missing:
                raise UserError(_(
                    'Planification impossible pour %(name)s : il '
                    'manque %(items)s.',
                    name=order.name, items=', '.join(missing)))
            order.write({'state': 'planned'})
        return True

    def action_assign(self):
        require_manager(self.env)
        for order in self:
            if order.state != 'planned':
                raise UserError(_(
                    'Seul un ordre planifié peut être assigné '
                    '(%(name)s est « %(state)s »).',
                    name=order.name,
                    state=STATE_LABELS.get(order.state, order.state)))
            if not order.user_id:
                raise UserError(_(
                    'Assignation impossible pour %(name)s : aucun '
                    'technicien renseigné.', name=order.name))
            order.write({'state': 'assigned'})
        return True

    def action_start(self):
        for order in self:
            order._check_field_actor()
            if order.state != 'assigned':
                raise UserError(_(
                    'Seul un ordre assigné peut démarrer '
                    '(%(name)s est « %(state)s »).',
                    name=order.name,
                    state=STATE_LABELS.get(order.state, order.state)))
            order.write({'state': 'in_progress'})
        return True

    def action_create_report(self):
        self.ensure_one()
        self._check_field_actor()
        if self.report_id:
            return self._open_report_action()
        if self.state != 'in_progress':
            raise UserError(_(
                'Le rapport se crée sur un ordre en cours '
                '(%(name)s est « %(state)s »).',
                name=self.name,
                state=STATE_LABELS.get(self.state, self.state)))
        report = self.env['ftth.installation.report'].create({
            'work_order_id': self.id,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Rapport d\'installation'),
            'res_model': 'ftth.installation.report',
            'res_id': report.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_open_report(self):
        self.ensure_one()
        if self.report_id:
            return self._open_report_action()
        if self.state == 'in_progress':
            return self.action_create_report()
        raise UserError(_(
            'Aucun rapport pour l\'ordre %(name)s.', name=self.name))

    def _complete_report(self, expected_result):
        """Gate commune de complétion succès/échec (§6, §8)."""
        self.ensure_one()
        self._check_field_actor()
        if self.state != 'in_progress':
            raise UserError(_(
                'Complétion impossible : l\'ordre %(name)s est '
                '« %(state)s » (seul un ordre en cours peut être '
                'terminé).',
                name=self.name,
                state=STATE_LABELS.get(self.state, self.state)))
        report = self.report_id
        if not report:
            raise UserError(_(
                'Complétion impossible : créez d\'abord le '
                'rapport d\'installation de l\'ordre %(name)s.',
                name=self.name))
        if report.result != expected_result:
            raise UserError(_(
                'Complétion impossible : le rapport de %(name)s '
                'n\'est pas au résultat attendu — vérifiez le '
                'résultat et, en échec, le motif d\'échec.',
                name=self.name))
        missing = self._report_missing(
            force_success=(expected_result == 'success'))
        if missing:
            raise UserError(missing_message(missing))
        # completed_by_id AVANT le passage en état terminal : le
        # verrou anti-altération (§5.3) protège ensuite le rapport.
        report.write({'completed_by_id': self.env.user.id})
        self.write({
            'state': 'completed' if expected_result == 'success'
            else 'failed',
            'completed_datetime': fields.Datetime.now(),
        })
        return True

    def action_complete_success(self):
        return self._complete_report('success')

    def action_complete_failure(self):
        return self._complete_report('failure')

    def action_create_reprise(self):
        require_manager(self.env)
        self.ensure_one()
        if self.state != 'failed':
            raise UserError(_(
                'Une reprise ne se crée que depuis un ordre en '
                'échec (%(name)s est « %(state)s »).',
                name=self.name,
                state=STATE_LABELS.get(self.state, self.state)))
        open_children = [
            child for child in self.child_order_ids
            if child.state != 'cancelled']
        if open_children:
            raise UserError(_(
                'L\'ordre %(name)s a déjà une reprise non annulée '
                '(%(child)s) : une seule reprise active par échec.',
                name=self.name, child=open_children[0].name))
        # Suffixe = tentative du parent (exemple figé §9.2/§16 :
        # parent tentative 1 → enfant tentative 2, suffixe -R1).
        child = self.env['ftth.work.order'].create({
            'operator_ref': '%s-R%s' % (self.operator_ref,
                                        self.attempt_number),
            'partner_id': self.partner_id.id,
            'client_partner_id': self.client_partner_id.id,
            'installation_address': self.installation_address,
            'act_rate_id': self.act_rate_id.id,
            'user_id': self.user_id.id or False,
            'assistant_user_id': self.assistant_user_id.id or False,
            'responsible_id': self.responsible_id.id,
            'planned_datetime': self.planned_datetime
            + timedelta(days=1) if self.planned_datetime else False,
            'parent_order_id': self.id,
            'attempt_number': (self.attempt_number or 1) + 1,
            'state': 'assigned' if self.user_id else 'planned',
            'notes': self.notes or False,
            'company_id': self.company_id.id,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ordre de travail FTTH'),
            'res_model': 'ftth.work.order',
            'res_id': child.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    # ------------------------------------------------------------------
    # Validation & facturation (§9.4) : brouillon direct, jamais posté
    # ------------------------------------------------------------------
    def _get_sale_journal(self, company):
        return self.env['account.journal'].with_company(company).search([
            ('type', '=', 'sale'),
            ('company_id', '=', company.id),
        ], limit=1, order='id')

    def _get_income_account(self, product, company):
        field_name = 'property_account_income_id'
        account = self.env['account.account']
        if product:
            product_company = product.with_company(company)
            if field_name in product._fields:
                account = product_company[field_name]
            if not account and product.product_tmpl_id:
                template = product.product_tmpl_id.with_company(company)
                if field_name in template._fields:
                    account = template[field_name]
        if not account:
            account = self.env['account.account'].search([
                ('company_ids', 'in', [company.id]),
                ('account_type', '=', 'income'),
            ], limit=1, order='code, id')
        return account

    def action_validate(self):
        require_manager(self.env)
        self.ensure_one()
        if self.invoice_move_id or self.invoice_line_id:
            raise UserError(_(
                'Ordre %(name)s déjà validé : la validation est '
                'idempotente, aucun second brouillon ne sera créé.',
                name=self.name))
        if self.state != 'completed':
            raise UserError(_(
                'Seul un ordre terminé peut être validé par le '
                'bureau (%(name)s est « %(state)s »).',
                name=self.name,
                state=STATE_LABELS.get(self.state, self.state)))
        if not self.report_id:
            raise UserError(_(
                'Validation impossible pour %(name)s : aucun '
                'rapport d\'installation lié.', name=self.name))
        missing = self._report_missing(force_success=True)
        if missing:
            raise UserError(missing_message(missing))
        self.invalidate_recordset(['billable_amount'])
        billable = self.billable_amount or 0.0
        values = {
            'state': 'validated',
            'validated_datetime': fields.Datetime.now(),
        }
        if billable > 0:
            journal = self._get_sale_journal(self.company_id)
            if not journal:
                raise UserError(_(
                    'Validation impossible : aucun journal de '
                    'vente pour la société %(company)s.',
                    company=self.company_id.name))
            product = self.act_rate_id.product_id
            account = self._get_income_account(product, self.company_id)
            if not account:
                raise UserError(_(
                    'Validation impossible : aucun compte de revenu '
                    'pour le produit « %(product)s » (société '
                    '%(company)s).',
                    product=product.display_name,
                    company=self.company_id.name))
            move = self.env['account.move'].with_company(
                self.company_id).create({
                    'move_type': 'out_invoice',
                    'partner_id': self.partner_id.id,
                    'company_id': self.company_id.id,
                    'journal_id': journal.id,
                    'invoice_date': fields.Date.context_today(self),
                    'invoice_line_ids': [fields.Command.create({
                        'product_id': product.id,
                        'name': '%s — %s' % (
                            self.act_rate_id.act_type_code,
                            self.operator_ref),
                        'quantity': 1,
                        'price_unit': billable,
                        'account_id': account.id,
                        'tax_ids': [fields.Command.set([])],
                    })],
                })
            lines = move.invoice_line_ids
            if len(lines) != 1:
                raise UserError(_(
                    'Validation impossible : le brouillon créé '
                    'pour %(name)s ne contient pas exactement une '
                    'ligne facturable.', name=self.name))
            values.update({
                'invoice_move_id': move.id,
                'invoice_line_id': lines.id,
            })
        self.write(values)
        return True

    def action_mark_invoiced(self):
        require_manager(self.env)
        self.ensure_one()
        if self.state != 'validated':
            raise UserError(_(
                'Seul un ordre validé peut être marqué facturé '
                '(%(name)s est « %(state)s »).',
                name=self.name,
                state=STATE_LABELS.get(self.state, self.state)))
        if not self.invoice_move_id:
            raise UserError(_(
                'Marquage facturé impossible pour %(name)s : '
                'aucun brouillon lié (acte non facturable).',
                name=self.name))
        if (self.billable_amount or 0.0) <= 0 \
                and not self.invoice_line_id:
            raise UserError(_(
                'Marquage facturé impossible pour %(name)s : '
                'montant facturable nul, aucun brouillon lié.',
                name=self.name))
        if self.invoice_move_id.state != 'posted':
            raise UserError(_(
                'Marquage facturé impossible pour %(name)s : le '
                'brouillon lié n\'est pas posté (le module ne '
                'poste jamais de facture).', name=self.name))
        self.write({
            'state': 'invoiced',
            'invoiced_datetime': fields.Datetime.now(),
        })
        return True

    def action_cancel(self):
        require_manager(self.env)
        self.ensure_one()
        if self.state not in ('draft', 'planned', 'assigned',
                               'in_progress'):
            raise UserError(_(
                'Annulation impossible : l\'ordre %(name)s est '
                '« %(state)s ».',
                name=self.name,
                state=STATE_LABELS.get(self.state, self.state)))
        if not normalize_ref(self.cancellation_reason):
            raise UserError(_(
                'Annulation impossible pour %(name)s : le motif '
                'd\'annulation est obligatoire.', name=self.name))
        self.write({'state': 'cancelled'})
        return True

    def action_open_invoice(self):
        require_manager(self.env)
        self.ensure_one()
        if not self.invoice_move_id:
            raise UserError(_(
                'Aucune facture liée à l\'ordre %(name)s.',
                name=self.name))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Facture client'),
            'res_model': 'account.move',
            'res_id': self.invoice_move_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_print_report(self):
        self.ensure_one()
        report = self.report_id
        if not report:
            raise UserError(_(
                'Impression impossible pour %(name)s : aucun '
                'rapport d\'installation lié.', name=self.name))
        missing = self._report_missing()
        if missing:
            raise UserError(missing_message(missing))
        report_action = self.env.ref(
            'ftth_install_manager.ftth_installation_report_pdf',
            raise_if_not_found=False)
        if not report_action:
            raise UserError(_(
                'Le rapport PDF « Rapport de raccordement FTTH » '
                'est introuvable : le module n\'est pas entièrement '
                'installé.'))
        # config=False obligatoire : sinon le redirect vers le
        # configurateur de layout prend la main (§14.1).
        return report_action.report_action(report, config=False)

    # ------------------------------------------------------------------
    # Cron J+1 (§12.2) : hier exactement, anti-doublon d'activité
    # ------------------------------------------------------------------
    @api.model
    def cron_notify_overdue_orders(self):
        today = fields.Date.today()
        yesterday = today - timedelta(days=1)
        orders = self.search([
            ('scheduled_date', '=', yesterday),
            ('state', 'in', list(OPEN_STATES)),
            ('company_id.active', '=', True),
        ])
        for order in orders:
            schedule_open_activity(
                order, CRON_SUMMARY, today,
                user_id=order.responsible_id.id or False)
        return True

    # ------------------------------------------------------------------
    # Dashboard (§13) : recherches ordinaires, jamais sudo
    # ------------------------------------------------------------------
    @api.model
    def get_dashboard_data(self, company_id=None):
        company = self.env['res.company'].browse(company_id) \
            if company_id else self.env.company
        today = fields.Date.today()
        month_start = today.replace(day=1)
        next_month = (today.replace(day=28) + timedelta(days=4)) \
            .replace(day=1)
        month_end = next_month - timedelta(days=1)
        month_domain = [
            ('completed_date', '>=', month_start),
            ('completed_date', '<=', month_end),
        ]
        company_domain = [('company_id', '=', company.id)]

        Order = self.env['ftth.work.order']

        pending = Order.search(
            company_domain + [('state', '=', 'completed')])
        pending_amount = round(sum(pending.mapped('billable_amount')), 2)

        first_visit = Order.search(company_domain + [
            ('attempt_number', '=', 1),
            ('state', 'in', list(SUCCESS_TERMINAL_STATES) + ['failed']),
        ] + month_domain)
        fv_denominator = len(first_visit)
        fv_numerator = len(first_visit.filtered(
            lambda order: order.state in SUCCESS_TERMINAL_STATES))
        fv_rate = round(100.0 * fv_numerator / fv_denominator, 2) \
            if fv_denominator else 0.0

        overdue_domain = company_domain + [
            ('state', 'in', list(OPEN_STATES)),
            ('scheduled_date', '<', today),
        ]
        overdue_count = Order.search_count(overdue_domain)

        invoiced_month = Order.search(company_domain + [
            ('state', 'in', ('validated', 'invoiced')),
        ] + month_domain)
        invoiced_amount = round(sum(invoiced_month.mapped('billed_amount')), 2)

        # by_state : zéro-rempli, ordre figé §6 (un seul search).
        all_orders = Order.search(company_domain)
        state_counts = Counter(all_orders.mapped('state'))
        by_state = [
            {'state': code, 'label': STATE_LABELS[code],
             'count': state_counts.get(code, 0)}
            for code, _label in STATE_SELECTION
        ]

        # by_failure_reason : échecs du mois par motif.
        failed_month = Order.search(company_domain + [
            ('state', '=', 'failed')] + month_domain)
        reason_groups = {}
        for order in failed_month:
            reason = order.failure_reason_id
            key = reason.id or False
            group = reason_groups.setdefault(key, {
                'failure_reason_id': key,
                'code': reason.code or False,
                'label': reason.name or False,
                'imputability': reason.imputability or False,
                'count': 0,
            })
            group['count'] += 1
        by_failure_reason = sorted(
            reason_groups.values(),
            key=lambda group: (-group['count'], group['label'] or ''))

        # by_technician (§9.6) : fusion des quatre ensembles du mois.
        tech_groups = {}

        def tech_entry(order):
            key = order.user_id.id or False
            entry = tech_groups.get(key)
            if entry is None:
                entry = {
                    'user_id': key,
                    'name': order.user_id.name if order.user_id
                    else _('Non assigné'),
                    'assigned_count': 0,
                    'completed_count': 0,
                    'failed_count': 0,
                    'validated_count': 0,
                }
                tech_groups[key] = entry
            return entry

        for order in Order.search(company_domain + [
                ('state', '!=', 'cancelled'),
                ('scheduled_date', '>=', month_start),
                ('scheduled_date', '<=', month_end)]):
            tech_entry(order)['assigned_count'] += 1
        for order in Order.search(company_domain + [
                ('state', 'in', list(SUCCESS_TERMINAL_STATES)),
        ] + month_domain):
            tech_entry(order)['completed_count'] += 1
        for order in failed_month:
            tech_entry(order)['failed_count'] += 1
        for order in invoiced_month:
            tech_entry(order)['validated_count'] += 1
        by_technician = sorted(
            tech_groups.values(),
            key=lambda entry: (entry['user_id'] is False,
                               entry['name'] or ''))

        overdue_orders = [
            {
                'id': order.id,
                'name': order.name,
                'operator_ref': order.operator_ref,
                'scheduled_date': order.scheduled_date.isoformat()
                if order.scheduled_date else False,
                'user_name': order.user_id.name or False,
            }
            for order in Order.search(
                overdue_domain, order='scheduled_date asc, id asc',
                limit=20)
        ]

        return {
            'company_id': company.id,
            'generated_at': fields.Datetime.now(),
            'kpi': {
                'pending_validation_count': len(pending),
                'pending_validation_amount': pending_amount,
                'first_visit_success_rate': fv_rate,
                'first_visit_numerator': fv_numerator,
                'first_visit_denominator': fv_denominator,
                'overdue_count': overdue_count,
                'invoiced_amount_month': invoiced_amount,
            },
            'by_state': by_state,
            'by_failure_reason': by_failure_reason,
            'by_technician': by_technician,
            'overdue_orders': overdue_orders,
        }

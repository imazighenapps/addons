# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .ftth_failure_reason import IMPUTABILITY_SELECTION
from .ftth_utils import (
    check_access_guard, inherit_company_id, missing_message,
    ref_id, report_missing_labels,
)

TERMINAL_ORDER_STATES = (
    'completed', 'failed', 'validated', 'invoiced', 'cancelled')

# Champs verrouillés quand l'ordre est terminal terrain ou au-delà
# (§5.3 garde anti-altération). ``ont_*`` = ont_product_id + ont_serial.
LOCKED_REPORT_FIELDS = frozenset([
    'result', 'failure_reason_id', 'ont_product_id', 'ont_serial',
    'fibers_spliced', 'power_dbm', 'attenuation_db',
    'photo_attachment_ids', 'client_signatory_name', 'signed_date',
])


class FtthInstallationReport(models.Model):
    _name = 'ftth.installation.report'
    _description = 'Rapport d\'installation FTTH (terrain)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    work_order_id = fields.Many2one(
        'ftth.work.order', string='Ordre de travail', required=True,
        ondelete='cascade', index=True,
        help='Ordre de travail lié (rapport unique 1–1).')
    # Jamais required=True sur un related stocké : sinon les
    # insertions imbriquées (ordre + rapport) cassent sur NOT NULL.
    company_id = fields.Many2one(
        'res.company', string='Société',
        related='work_order_id.company_id', store=True, readonly=True,
        index=True)
    partner_id = fields.Many2one(
        'res.partner', string='Donneur d\'ordre',
        related='work_order_id.partner_id', store=True, readonly=True,
        index=True)
    result = fields.Selection(
        [('success', 'Succès'), ('failure', 'Échec')],
        string='Résultat', required=True, default='success', index=True)
    failure_reason_id = fields.Many2one(
        'ftth.failure.reason', string='Motif d\'échec',
        ondelete='restrict', index=True,
        help='Obligatoire si résultat Échec, interdit si Succès.')
    imputability = fields.Selection(
        IMPUTABILITY_SELECTION, string='Imputabilité',
        related='failure_reason_id.imputability', store=True,
        readonly=True, index=True)
    ont_product_id = fields.Many2one(
        'product.product', string='Produit ONT installé',
        ondelete='restrict', index=True,
        help='Produit du catalogue, aucun mouvement de stock.')
    ont_serial = fields.Char(
        string='N° de série ONT', index=True, copy=False,
        help='Saisi en texte, exigé par la gate succès.')
    fibers_spliced = fields.Integer(
        string='Fibres soudées', required=True, default=0)
    power_dbm = fields.Float(
        string='Puissance optique (dBm)', digits=(10, 2),
        help='0 = non renseigné (limitation V1 assumée).')
    attenuation_db = fields.Float(
        string='Atténuation (dB)', digits=(10, 2),
        help='0 = non renseigné (limitation V1 assumée).')
    photo_attachment_ids = fields.Many2many(
        'ir.attachment', string='Photos',
        relation='ftth_report_photo_att_rel',
        column1='report_id', column2='attachment_id',
        help='Preuves photo jointes au rapport (gate photo).')
    test_attachment_ids = fields.Many2many(
        'ir.attachment', string='Fichiers de test',
        relation='ftth_report_test_att_rel',
        column1='report_id', column2='attachment_id',
        help='Fichier de test joint tel quel, jamais parsé en V1.')
    client_signatory_name = fields.Char(
        string='Signataire client',
        help='Nom du signataire relevé sur place — aucune signature '
             'électronique qualifiée.')
    signed_date = fields.Date(string='Date de signature')
    notes = fields.Text(string='Observations terrain')
    is_complete = fields.Boolean(
        string='Rapport complet', compute='_compute_is_complete',
        store=True, readonly=True, index=True,
        help='Gate §8.2 relue sur la grille courante de l\'acte.')
    completed_by_id = fields.Many2one(
        'res.users', string='Complété par', readonly=True,
        ondelete='set null',
        help='Renseigné par les actions de complétion.')

    _sql_constraints = [
        ('ftth_report_work_order_unique',
         'UNIQUE(work_order_id)',
         'Cet ordre de travail a déjà son rapport d\'installation.'),
        ('ftth_report_fibers_check',
         'CHECK(fibers_spliced >= 0)',
         'Le nombre de fibres soudées ne peut pas être négatif.'),
    ]

    @api.depends(
        'result', 'failure_reason_id', 'ont_serial', 'fibers_spliced',
        'power_dbm', 'attenuation_db', 'client_signatory_name',
        'signed_date', 'photo_attachment_ids',
        'work_order_id.act_rate_id.require_measure',
        'work_order_id.act_rate_id.require_photo',
        'work_order_id.act_rate_id.require_signature')
    def _compute_is_complete(self):
        for report in self:
            report.is_complete = not report_missing_labels(report)

    # ------------------------------------------------------------------
    # Gardes pré-création (§5.2) + héritage company_id
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(
            self.env, vals_list, 'work_order_id', 'ftth.work.order')
        seen = set()
        order_ids = []
        for vals in vals_list:
            order_id = ref_id(vals.get('work_order_id'))
            if not order_id:
                continue
            if order_id in seen:
                raise ValidationError(_(
                    'Doublon dans le lot de création : un seul '
                    'rapport par ordre de travail.'))
            seen.add(order_id)
            order_ids.append(order_id)
        if order_ids:
            existing = self.with_context(active_test=False).search([
                ('work_order_id', 'in', order_ids)])
            if existing:
                order = existing.work_order_id
                raise ValidationError(_(
                    'L\'ordre %(name)s a déjà son rapport '
                    'd\'installation.', name=order.name or order.id))
        records = super().create(vals_list)
        # Post-create (§5.4) : ordre déjà terminal + photo exigée
        # sans photo jointe ⇒ refus (rollback de la création).
        records._check_photo_gate_terminal()
        return records

    def _check_terminal_lock(self, vals):
        """Anti-altération (§5.3) : ordre terminal ⇒ champs terrain
        verrouillés. Lecture d'existence en sudo pour que les règles
        de visibilité n'affaiblissent jamais le verrou."""
        touched = LOCKED_REPORT_FIELDS.intersection(vals)
        if not touched or not self:
            return
        locked_ids = self.env['ftth.work.order'].sudo().search([
            ('id', 'in', self.mapped('work_order_id').ids),
            ('state', 'in', list(TERMINAL_ORDER_STATES)),
        ]).ids
        if locked_ids:
            names = self.env['ftth.work.order'].sudo().browse(
                locked_ids).mapped('name')
            raise ValidationError(_(
                'Rapport verrouillé : l\'ordre %(orders)s est dans '
                'un état terminal terrain ou au-delà, les champs '
                '%(fields)s ne sont plus modifiables.',
                orders=', '.join(names), fields=', '.join(sorted(touched))))

    def _check_photo_gate_terminal(self):
        """Contrôle m2m requis en post-write (§5.4) : ordre déjà
        terminal + grille exigeant une photo sans photo jointe."""
        for report in self:
            order = report.work_order_id
            if not order or order.state not in TERMINAL_ORDER_STATES:
                continue
            # La gate photo ne vise que les succès : un échec
            # correctement imputé est complet sans photo (§8.2).
            if report.result != 'success':
                continue
            rate = order.act_rate_id
            if rate and rate.require_photo:
                report.invalidate_recordset(
                    ['photo_attachment_ids', 'test_attachment_ids',
                     'is_complete'])
                if not report.photo_attachment_ids:
                    raise ValidationError(_(
                        'Photo obligatoire pour l\'ordre %(name)s '
                        'déjà terminé : joignez au moins une photo '
                        'au rapport.', name=order.name))

    def write(self, vals):
        self._check_terminal_lock(vals)
        result = super().write(vals)
        self._check_photo_gate_terminal()
        return result

    def unlink(self):
        # (1) Access rights first, business guards second (aucune
        # garde métier V1 au-delà des droits manager).
        check_access_guard(self, 'unlink')
        return super().unlink()

    # ------------------------------------------------------------------
    # Contraintes Python (§5.3)
    # ------------------------------------------------------------------
    @api.constrains('fibers_spliced')
    def _check_fibers_non_negative(self):
        for report in self:
            if (report.fibers_spliced or 0) < 0:
                raise ValidationError(_(
                    'Le nombre de fibres soudées ne peut pas être '
                    'négatif.'))

    @api.constrains('result', 'failure_reason_id')
    def _check_result_failure_reason(self):
        for report in self:
            if report.result == 'failure' \
                    and not report.failure_reason_id:
                raise ValidationError(_(
                    'Un rapport en échec exige un motif d\'échec.'))
            if report.result == 'success' and report.failure_reason_id:
                raise ValidationError(_(
                    'Un rapport en succès ne peut pas porter de '
                    'motif d\'échec.'))

    # ------------------------------------------------------------------
    # Impression (§14.1) : même gate que l'ordre, config=False
    # ------------------------------------------------------------------
    def action_print_report(self):
        self.ensure_one()
        self.invalidate_recordset(
            ['photo_attachment_ids', 'test_attachment_ids', 'is_complete'])
        missing = report_missing_labels(self)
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
        # configurateur de layout prend la main.
        return report_action.report_action(self, config=False)

    def action_open_work_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ordre de travail FTTH'),
            'res_model': 'ftth.work.order',
            'res_id': self.work_order_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

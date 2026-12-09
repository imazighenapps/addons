# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .ftth_utils import check_access_guard, normalize_ref, ref_id

IMPUTABILITY_SELECTION = [
    ('operator', 'Donneur d\'ordre'),
    ('client', 'Client'),
    ('installer', 'Installateur'),
]


class FtthFailureReason(models.Model):
    _name = 'ftth.failure.reason'
    _description = 'Motif d\'échec FTTH configurable'
    _order = 'sequence, code, id'
    _check_company_auto = True

    name = fields.Char(string='Libellé', required=True)
    code = fields.Char(
        string='Code', required=True, index=True,
        help='Code court, normalisé strip() à la création. '
             'Unique par société.')
    imputability = fields.Selection(
        IMPUTABILITY_SELECTION, string='Imputabilité', required=True,
        index=True,
        help='Pilote le prix de la reprise : donneur d\'ordre ou '
             'client = prix de reprise, installateur = 0 €.')
    description = fields.Text(string='Description')
    sequence = fields.Integer(
        string='Séquence', required=True, default=10)
    active = fields.Boolean(
        string='Actif', required=True, default=True)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')

    _sql_constraints = [
        ('ftth_failure_reason_code_unique',
         'UNIQUE(code, company_id)',
         'Ce code de motif d\'échec existe déjà dans cette société.'),
    ]

    # ------------------------------------------------------------------
    # Gardes pré-création (§5.2) : strip() + unicité avant super().
    # ------------------------------------------------------------------
    def _check_code_uniqueness(self, vals_list, exclude_ids=()):
        seen = {}
        by_company = {}
        for vals in vals_list:
            code = normalize_ref(vals.get('code'))
            company_id = ref_id(vals.get('company_id')) \
                or self.env.company.id
            if not code:
                continue
            key = (code, company_id)
            if key in seen:
                raise ValidationError(_(
                    'Code motif « %(code)s » en doublon dans le lot '
                    'de création pour cette société.', code=code))
            seen[key] = True
            by_company.setdefault(company_id, set()).add(code)
        if not by_company:
            return
        domain = [('company_id', 'in', list(by_company.keys()))]
        if exclude_ids:
            domain.append(('id', 'not in', list(exclude_ids)))
        for reason in self.with_context(active_test=False).search(domain):
            wanted = by_company.get(
                reason.company_id.id or self.env.company.id)
            if wanted and normalize_ref(reason.code) in wanted:
                raise ValidationError(_(
                    'Le motif « %(code)s » existe déjà dans cette '
                    'société.', code=reason.code))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code'):
                vals['code'] = normalize_ref(vals['code'])
        self._check_code_uniqueness(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('code'):
            vals = dict(vals)
            vals['code'] = normalize_ref(vals['code'])
        return super().write(vals)

    def unlink(self):
        # (1) Access rights first, business guards second (aucune
        # garde métier V1 sur les motifs ; le restrict relationnel
        # protège les rapports qui les référencent).
        check_access_guard(self, 'unlink')
        return super().unlink()

    # ------------------------------------------------------------------
    # Contraintes Python (§5.3, double de l'UNIQUE SQL)
    # ------------------------------------------------------------------
    @api.constrains('code', 'company_id')
    def _check_code_unique(self):
        for reason in self:
            code = normalize_ref(reason.code)
            if not code:
                continue
            duplicate = self.with_context(active_test=False).search([
                ('code', '=', code),
                ('company_id', '=', reason.company_id.id),
                ('id', '!=', reason.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'Le motif « %(code)s » existe déjà dans cette '
                    'société.', code=code))

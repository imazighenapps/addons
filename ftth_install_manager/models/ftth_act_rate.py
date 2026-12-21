# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .ftth_utils import check_access_guard, normalize_ref, ref_id


class FtthActRate(models.Model):
    _name = 'ftth.act.rate'
    _description = 'Grille tarifaire FTTH par donneur d\'ordre et acte'
    _order = 'act_type_code, id'
    _check_company_auto = True

    name = fields.Char(string='Libellé de l\'acte', required=True)
    partner_id = fields.Many2one(
        'res.partner', string='Donneur d\'ordre', required=True,
        ondelete='restrict', index=True,
        help='Partenaire donneur facturé à l\'acte.')
    act_type_code = fields.Char(
        string='Code type d\'acte', required=True, index=True,
        help='Code libre opérateur (ex. FTTH-INSTALL), normalisé '
             'strip() à la création.')
    product_id = fields.Many2one(
        'product.product', string='Produit facturé', required=True,
        ondelete='restrict', index=True,
        domain="[('type', '=', 'service'), ('sale_ok', '=', True)]",
        help='Produit service porté par la ligne de facture.')
    unit_price = fields.Monetary(
        string='Prix acte (1re visite)', required=True, default=0.0,
        currency_field='currency_id',
        help='Prix facturable d\'un acte initial validé.')
    reprise_price = fields.Monetary(
        string='Prix de reprise', required=True, default=0.0,
        currency_field='currency_id',
        help='Prix facturable d\'une reprise après échec imputable '
             'au donneur d\'ordre ou au client.')
    failure_penalty = fields.Monetary(
        string='Pénalité d\'échec (informative)', required=True,
        default=0.0, currency_field='currency_id',
        help='Informatif V1 : aucune déduction automatique ni sur '
             'la reprise ni sur la facture (spec §9.3).')
    require_measure = fields.Boolean(
        string='Mesures obligatoires', required=True, default=True,
        help='Gate : puissance et atténuation exigées au rapport.')
    require_photo = fields.Boolean(
        string='Photo obligatoire', required=True, default=True,
        help='Gate : au moins une photo jointe au rapport.')
    require_signature = fields.Boolean(
        string='Signature obligatoire', required=True, default=True,
        help='Gate : nom du signataire et date de signature exigés.')
    active = fields.Boolean(
        string='Actif', required=True, default=True)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')
    currency_id = fields.Many2one(
        'res.currency', string='Devise', related='company_id.currency_id',
        store=True, readonly=True)

    _sql_constraints = [
        ('ftth_act_rate_partner_code_unique',
         'UNIQUE(partner_id, act_type_code, company_id)',
         'Cette grille existe déjà pour ce donneur d\'ordre, ce '
         'code d\'acte et cette société.'),
        ('ftth_act_rate_price_check',
         'CHECK(unit_price >= 0 AND reprise_price >= 0 '
         'AND failure_penalty >= 0)',
         'Les prix de la grille ne peuvent pas être négatifs.'),
    ]

    # ------------------------------------------------------------------
    # Gardes pré-création (§5.2) : strip() + unicité avant super().
    # ------------------------------------------------------------------
    def _check_rate_uniqueness(self, vals_list, exclude_ids=()):
        seen = {}
        by_company = {}
        for vals in vals_list:
            code = normalize_ref(vals.get('act_type_code'))
            partner_id = ref_id(vals.get('partner_id'))
            company_id = ref_id(vals.get('company_id')) or self.env.company.id
            if not code or not partner_id:
                continue
            key = (partner_id, code, company_id)
            if key in seen:
                raise ValidationError(_(
                    'Code d\'acte « %(code)s » en doublon dans le lot '
                    'de création pour ce donneur d\'ordre.',
                    code=code))
            seen[key] = True
            by_company.setdefault(company_id, set()).add((partner_id, code))
        if not by_company:
            return
        domain = [('company_id', 'in', list(by_company.keys()))]
        if exclude_ids:
            domain.append(('id', 'not in', list(exclude_ids)))
        for rate in self.with_context(active_test=False).search(domain):
            wanted = by_company.get(rate.company_id.id or self.env.company.id)
            if wanted and (rate.partner_id.id,
                           normalize_ref(rate.act_type_code)) in wanted:
                raise ValidationError(_(
                    'La grille « %(code)s » existe déjà pour ce '
                    'donneur d\'ordre dans cette société.',
                    code=rate.act_type_code))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('act_type_code'):
                vals['act_type_code'] = normalize_ref(
                    vals['act_type_code'])
        self._check_rate_uniqueness(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('act_type_code'):
            vals = dict(vals)
            vals['act_type_code'] = normalize_ref(vals['act_type_code'])
        return super().write(vals)

    def unlink(self):
        # (1) Access rights first, business guards second (aucune
        # garde métier V1 sur la grille).
        check_access_guard(self, 'unlink')
        return super().unlink()

    # ------------------------------------------------------------------
    # Contraintes Python (§5.3, double du CHECK/UNIQUE SQL)
    # ------------------------------------------------------------------
    @api.constrains('partner_id', 'act_type_code', 'company_id')
    def _check_partner_code_unique(self):
        for rate in self:
            code = normalize_ref(rate.act_type_code)
            if not code or not rate.partner_id:
                continue
            duplicate = self.with_context(active_test=False).search([
                ('partner_id', '=', rate.partner_id.id),
                ('act_type_code', '=', code),
                ('company_id', '=', rate.company_id.id),
                ('id', '!=', rate.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'La grille « %(code)s » existe déjà pour ce '
                    'donneur d\'ordre dans cette société.',
                    code=code))

    @api.constrains('unit_price', 'reprise_price', 'failure_penalty')
    def _check_prices_non_negative(self):
        for rate in self:
            if (rate.unit_price or 0) < 0 or (rate.reprise_price or 0) < 0 \
                    or (rate.failure_penalty or 0) < 0:
                raise ValidationError(_(
                    'Les prix de la grille « %(name)s » ne peuvent '
                    'pas être négatifs.', name=rate.name))

# -*- coding: utf-8 -*-
"""Contenants chez le client — ``uco.container``.

Code étiquette unique par société (normalisé trim + majuscules) ;
statut ``empty``/``full`` suivi par le workflow des enlèvements
(champ ordinaire, pas un compute).
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .uco_utils import (
    check_access_guard,
    check_code_uniqueness,
    inherit_company_id,
)


class UcoContainer(models.Model):
    _name = 'uco.container'
    _description = 'Contenant chez le client'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'code, id'
    _check_company_auto = True

    name = fields.Char(string='Libellé', required=True, tracking=True)
    code = fields.Char(
        string='Code étiquette', required=True, index=True,
        tracking=True,
        help='Code scanné/saisi sur le terrain, unique par société '
             '(enregistré en majuscules sans espaces de bord).')
    contract_id = fields.Many2one(
        'uco.contract', string='Contrat (site)', required=True,
        ondelete='restrict', check_company=True, tracking=True)
    partner_id = fields.Many2one(
        'res.partner', string='Producteur', related='contract_id.partner_id',
        store=True, readonly=True)
    company_id = fields.Many2one(
        'res.company', string='Société', related='contract_id.company_id',
        store=True, readonly=True, index=True)
    container_type = fields.Selection([
        ('drum', 'Bidon / fût'),
        ('ibc', 'IBC'),
        ('client_tank', 'Cuve client'),
    ], string='Type', required=True, default='drum', tracking=True)
    capacity_litres = fields.Float(
        string='Capacité (L)', required=True, digits=(16, 2))
    status = fields.Selection([
        ('empty', 'Vide'),
        ('full', 'Plein'),
    ], string='Statut', required=True, default='empty', copy=False,
        tracking=True, index=True)
    status_since = fields.Datetime(string='Statut depuis')
    estimated_level_pct = fields.Float(
        string='Niveau estimé (%)', default=0.0, digits=(16, 2))
    placed_date = fields.Date(string='Date de pose')
    pickup_line_ids = fields.One2many(
        'uco.pickup.line', 'container_id', string='Lignes d\'enlèvement')
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('uco_container_code_company_unique', 'UNIQUE(code, company_id)',
         'Ce code contenant existe déjà pour cette société.'),
        ('uco_container_capacity_check', 'CHECK(capacity_litres > 0)',
         'La capacité du contenant doit être supérieure à 0 litre.'),
    ]

    def _pre_write_values(self, vals, records=None):
        """Gardes pré-écriture : capacité, niveau, code normalisé."""
        capacity = vals.get('capacity_litres')
        if capacity is not None and capacity <= 0:
            raise ValidationError(_(
                'La capacité du contenant « %(code)s » doit être '
                'supérieure à 0 litre.',
                code=vals.get('code') or (records.code if records
                                          else '')))
        level = vals.get('estimated_level_pct')
        if level is not None and not 0 <= level <= 100:
            raise ValidationError(_(
                'Le niveau estimé « %(value)s %% » du contenant doit '
                'être compris entre 0 et 100.', value=level))

    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(
            self.env, vals_list, 'contract_id', 'uco.contract')
        # Le code est normalisé par la garde (trim + majuscules).
        check_code_uniqueness(
            self.env, 'uco.container', 'code', vals_list)
        for vals in vals_list:
            self._pre_write_values(vals)
            if vals.get('status') and not vals.get('status_since'):
                vals['status_since'] = fields.Datetime.now()
        return super().create(vals_list)

    def write(self, vals):
        self._pre_write_values(vals, records=self[:1] if len(self) == 1
                               else None)
        if vals.get('code') is not None:
            probe = dict(vals)
            # Société du premier enregistrement (company liée au contrat).
            probe.setdefault('company_id', self[:1].company_id.id
                             if self else self.env.company.id)
            check_code_uniqueness(
                self.env, 'uco.container', 'code', [probe],
                exclude_ids=self.ids)
            vals['code'] = probe['code']
        # Horodatage de chaque bascule de statut effective.
        if 'status' in vals and 'status_since' not in vals:
            if any(record.status != vals['status'] for record in self):
                vals = dict(vals)
                vals['status_since'] = fields.Datetime.now()
        return super().write(vals)

    @api.constrains('capacity_litres', 'estimated_level_pct', 'code',
                    'company_id', 'contract_id')
    def _constrains_container(self):
        for container in self:
            if container.capacity_litres <= 0:
                raise ValidationError(_(
                    'La capacité du contenant « %(code)s » doit être '
                    'supérieure à 0 litre.', code=container.code))
            if not 0 <= (container.estimated_level_pct or 0.0) <= 100:
                raise ValidationError(_(
                    'Le niveau estimé du contenant « %(code)s » doit '
                    'être compris entre 0 et 100.', code=container.code))
            if (container.company_id and container.contract_id.company_id
                    and container.company_id
                    != container.contract_id.company_id):
                raise ValidationError(_(
                    'Le contenant « %(code)s » n\'appartient pas à la '
                    'société de son contrat.', code=container.code))

    def unlink(self):
        check_access_guard(self, 'unlink')
        for container in self:
            if container.pickup_line_ids:
                raise ValidationError(_(
                    'Le contenant « %(code)s » a des lignes '
                    'd\'enlèvement : il ne peut pas être supprimé.',
                    code=container.code))
        return super().unlink()

    # ------------------------------------------------------------------
    # Bascule de statut pilotée par le workflow (§8.3)
    # ------------------------------------------------------------------
    def _set_status(self, new_status):
        """Passe les contenants au statut donné (horodaté si changé)."""
        changed = self.filtered(lambda c: c.status != new_status)
        if changed:
            changed.write({
                'status': new_status,
                'status_since': fields.Datetime.now(),
            })
        return changed

    def action_mark_full(self):
        self._set_status('full')
        return True

# -*- coding: utf-8 -*-
"""Mouvements de stock des biens client — ``hl.storage_move``.

Ce n'est pas un stock fournisseur : aucun lien ``stock.*``, aucune
quantité fournisseur. L'état et l'emplacement courants d'un carton sont
ceux de son dernier mouvement (§14.5). Les boutons de visite passent
uniquement par ``create_visit_move`` (idempotence par visite).
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .hl_utils import (
    assign_sequences,
    check_access_guard,
    check_code_uniqueness,
    inherit_company_id,
)

MANAGER_GROUP = 'holiday_lighting_manager.group_holiday_lighting_manager'


class HlStorageMove(models.Model):
    _name = 'hl.storage_move'
    _description = 'Mouvement de stockage de bien client'
    _order = 'move_date desc, id desc'
    _rec_name = 'name'

    name = fields.Char(required=True, default=False)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        index=True, ondelete='restrict')
    box_id = fields.Many2one(
        'hl.client_box', required=True, ondelete='restrict', index=True,
        check_company=True, string='Carton')
    property_id = fields.Many2one(
        'hl.property', related='box_id.property_id', store=True,
        readonly=True, check_company=True, string='Propriété')
    partner_id = fields.Many2one(
        'res.partner', related='box_id.partner_id', store=True,
        readonly=True, string='Client propriétaire')
    contract_id = fields.Many2one(
        'hl.contract', ondelete='set null', index=True, string='Contrat',
        check_company=True)
    visit_id = fields.Many2one(
        'hl.visit', ondelete='set null', index=True, string='Visite',
        check_company=True)
    move_type = fields.Selection([
        ('in', 'Entrée en stockage'),
        ('out', 'Sortie vers le site'),
    ], required=True, string='Type de mouvement')
    move_date = fields.Datetime(
        required=True, default=fields.Datetime.now, string='Date du mouvement')
    storage_location = fields.Char(string='Emplacement')
    reason = fields.Char(string='Motif')
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('hl_storage_move_name_company_unique',
         'UNIQUE(name, company_id)',
         'Le nom de mouvement existe déjà pour cette société.'),
        # Les visit_id nuls restent distincts en PostgreSQL : les mouvements
        # manuels sans visite ne sont pas bridés par cette unicité.
        ('hl_storage_move_box_visit_type_unique',
         'UNIQUE(box_id, visit_id, move_type, company_id)',
         'Un mouvement de ce type existe déjà pour ce carton sur cette '
         'visite.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        assign_sequences(self.env, vals_list, 'name', 'hl.storage_move')
        # company_id hérité du carton si non fourni (boutons inclus).
        inherit_company_id(self.env, vals_list, 'box_id', 'hl.client_box')
        check_code_uniqueness(self.env, 'hl.storage_move', 'name', vals_list)
        self._check_move_values(vals_list)
        return super().create(vals_list)

    def _check_move_values(self, vals_list):
        """Gardes pré-création §13.3 : ancrage, anti-doublon, cohérence."""
        box_ids = {vals['box_id'] for vals in vals_list if vals.get('box_id')}
        contract_ids = {
            vals['contract_id'] for vals in vals_list if vals.get('contract_id')}
        visit_ids = {vals['visit_id'] for vals in vals_list if vals.get('visit_id')}
        boxes = self.env['hl.client_box'].browse(sorted(box_ids))
        contracts = self.env['hl.contract'].browse(sorted(contract_ids))
        visits = self.env['hl.visit'].browse(sorted(visit_ids))
        box_property = {box.id: box.property_id.id for box in boxes}
        contract_property = {
            contract.id: contract.property_id.id for contract in contracts}
        visit_contract = {visit.id: visit.contract_id.id for visit in visits}
        visit_property = {visit.id: visit.property_id.id for visit in visits}

        # Anti-doublon par visite : intra-lot puis contre la base (batch).
        seen = set()
        for vals in vals_list:
            if vals.get('visit_id'):
                key = (
                    vals.get('box_id'), vals.get('visit_id'),
                    vals.get('move_type'),
                    vals.get('company_id') or self.env.company.id)
                if key in seen:
                    raise ValidationError(_(
                        'Mouvement en doublon pour ce carton sur cette '
                        'visite dans le lot de création.'))
                seen.add(key)
        if seen:
            existing = self.env['hl.storage_move'].search([
                ('box_id', 'in', sorted(box_ids)),
                ('visit_id', 'in', sorted(visit_ids)),
                ('move_type', 'in', ['in', 'out']),
            ])
            existing_keys = {
                (move.box_id.id, move.visit_id.id, move.move_type,
                 move.company_id.id) for move in existing}
            for key in seen:
                if key in existing_keys:
                    raise ValidationError(_(
                        'Un mouvement de ce type existe déjà pour ce '
                        'carton sur cette visite.'))

        for vals in vals_list:
            box_id = vals.get('box_id')
            contract_id = vals.get('contract_id')
            visit_id = vals.get('visit_id')
            if not contract_id and not visit_id:
                raise ValidationError(_(
                    'Un mouvement doit être rattaché à un contrat ou à '
                    'une visite.'))
            if contract_id and box_id:
                if box_property.get(box_id) != contract_property.get(contract_id):
                    raise ValidationError(_(
                        'Le carton n’appartient pas à la propriété du '
                        'contrat du mouvement.'))
            if visit_id and contract_id:
                if visit_contract.get(visit_id) != contract_id:
                    raise ValidationError(_(
                        'La visite du mouvement n’appartient pas au '
                        'contrat du mouvement.'))
            if visit_id and box_id:
                if visit_property.get(visit_id) != box_property.get(box_id):
                    raise ValidationError(_(
                        'Le carton n’appartient pas à la propriété de '
                        'la visite du mouvement.'))

    @api.constrains('box_id', 'contract_id', 'visit_id')
    def _check_move_consistency(self):
        for record in self:
            if not record.contract_id and not record.visit_id:
                raise ValidationError(_(
                    'Un mouvement doit être rattaché à un contrat ou à '
                    'une visite.'))
            if record.contract_id and record.box_id:
                if record.box_id.property_id.id != record.contract_id.property_id.id:
                    raise ValidationError(_(
                        'Le carton n’appartient pas à la propriété du '
                        'contrat du mouvement.'))
            if record.visit_id and record.contract_id:
                if record.visit_id.contract_id.id != record.contract_id.id:
                    raise ValidationError(_(
                        'La visite du mouvement n’appartient pas au '
                        'contrat du mouvement.'))
            if record.visit_id and record.box_id:
                if record.visit_id.property_id.id != record.box_id.property_id.id:
                    raise ValidationError(_(
                        'Le carton n’appartient pas à la propriété de '
                        'la visite du mouvement.'))

    def write(self, vals):
        check_access_guard(self, 'write')
        for record in self:
            if record.visit_id and record.visit_id.state == 'done':
                # Correction tracée uniquement : manager + motif fourni.
                reason = (vals.get('reason') or '').strip()
                if not (self.env.user.has_group(MANAGER_GROUP) and reason):
                    raise ValidationError(_(
                        'Les mouvements d’une visite clôturée sont '
                        'verrouillés (correction manager avec motif '
                        'uniquement).'))
        return super().write(vals)

    def unlink(self):
        check_access_guard(self, 'unlink')
        for record in self:
            if record.visit_id and record.visit_id.state == 'done':
                raise ValidationError(_(
                    'Les mouvements d’une visite clôturée ne peuvent '
                    'pas être supprimés.'))
        return super().unlink()

    @api.model
    def create_visit_move(self, box, visit, move_type, storage_location, reason):
        """Mouvement d'une visite, idempotent par (carton, visite, type).

        Cherche un mouvement existant ``(box_id, visit_id, move_type)``
        et le retourne sans rien créer ; sinon crée le mouvement avec
        ``contract_id`` de la visite et ``company_id`` du carton. Les
        boutons de visite passent uniquement par cette méthode.
        """
        existing = self.search([
            ('box_id', '=', box.id),
            ('visit_id', '=', visit.id),
            ('move_type', '=', move_type),
        ], limit=1, order='id')
        if existing:
            return existing
        return self.create({
            'box_id': box.id,
            'visit_id': visit.id,
            'contract_id': visit.contract_id.id,
            'company_id': box.company_id.id,
            'move_type': move_type,
            'move_date': fields.Datetime.now(),
            'storage_location': storage_location,
            'reason': reason,
        })

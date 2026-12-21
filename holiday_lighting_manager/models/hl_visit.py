# -*- coding: utf-8 -*-
"""Visites (pose / dépannage / démontage) et checklist — ``hl.visit``.

L'équipe n'est requise qu'à la clôture (les visites générées à la
confirmation sont sans équipe). Les sorties/retours de cartons passent
par les boutons explicites ``action_issue_boxes`` /
``action_receive_boxes``, idempotents par visite. La signature client est
une déclaration saisie (nom + date serveur), sans valeur juridique
revendiquée.
"""

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .hl_utils import (
    assign_sequences,
    check_access_guard,
    check_code_uniqueness,
    inherit_company_id,
)

# Lignes de checklist générées à la création si aucune n'est fournie (§14.2).
DEFAULT_CHECKLIST = {
    'installation': [
        'Échelle / accès sécurisé vérifié',
        'Plan zones relu sur site',
        'Photos avant prises',
        'Cartons sortis du stock',
        'Photos après prises',
    ],
    'removal': [
        'Photos avant démontage',
        'Cartons inventoriés sur site',
        'Photos cartons fermés',
        'Étiquettes vérifiées',
    ],
    'corrective': [
        'Diagnostic sur site',
        'Dépannage effectué',
        'Photos après intervention',
    ],
}


class HlVisit(models.Model):
    _name = 'hl.visit'
    _description = 'Visite — pose, dépannage ou démontage'
    _order = 'date_planned, sequence_order, id'
    _rec_name = 'name'

    name = fields.Char(required=True, default=False)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        index=True, ondelete='restrict')
    contract_id = fields.Many2one(
        'hl.contract', required=True, ondelete='restrict', index=True,
        check_company=True, string='Contrat')
    property_id = fields.Many2one(
        'hl.property', related='contract_id.property_id', store=True,
        readonly=True, check_company=True, string='Propriété')
    partner_id = fields.Many2one(
        'res.partner', related='contract_id.partner_id', store=True,
        readonly=True, string='Client')
    visit_type = fields.Selection([
        ('installation', 'Pose'),
        ('removal', 'Démontage'),
        ('corrective', 'Dépannage'),
    ], required=True, default='installation', string='Type de visite')
    state = fields.Selection([
        ('planned', 'Planifiée'),
        ('done', 'Terminée'),
        ('cancelled', 'Annulée'),
    ], required=True, default='planned', string='État')
    date_planned = fields.Datetime(required=True, string='Date prévue')
    date_stop = fields.Datetime(
        compute='_compute_date_stop', store=True, string='Fin prévue')
    date_done = fields.Datetime(string='Terminée le')
    sequence_order = fields.Integer(default=10, string='Ordre de tournée')
    team_ids = fields.Many2many(
        'res.users', relation='hl_visit_team_rel', string='Équipe')
    instructions = fields.Text(string='Consignes terrain')
    checklist_line_ids = fields.One2many(
        'hl.visit.checklist.line', 'visit_id', string='Checklist')
    checklist_required_count = fields.Integer(
        compute='_compute_checklist_counts', store=True,
        string='Lignes requises')
    checklist_required_done_count = fields.Integer(
        compute='_compute_checklist_counts', store=True,
        string='Lignes requises cochées')
    box_ids = fields.Many2many(
        'hl.client_box', relation='hl_visit_box_rel', string='Cartons attendus')
    storage_move_ids = fields.One2many(
        'hl.storage_move', 'visit_id', string='Mouvements de la visite')
    receipt_location = fields.Char(string='Emplacement de rangement')
    discrepancy_reason = fields.Text(string='Motif d’écart')
    attachment_ids = fields.Many2many(
        'ir.attachment', relation='hl_visit_attachment_rel',
        string='Photos avant/après')
    client_signed_by_name = fields.Char(string='Signée par le client (nom)')
    client_signed_at = fields.Datetime(string='Signature client le')
    signed_by_user_id = fields.Many2one(
        'res.users', ondelete='set null', string='Clôturée par')
    completion_notes = fields.Text(string='Compte-rendu terrain')
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('hl_visit_name_company_unique',
         'UNIQUE(name, company_id)',
         'Le nom de visite existe déjà pour cette société.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        assign_sequences(self.env, vals_list, 'name', 'hl.visit')
        check_code_uniqueness(self.env, 'hl.visit', 'name', vals_list)
        records = super().create(vals_list)
        line_vals = []
        for record, vals in zip(records, vals_list):
            # Contrôle m2m post-création (§13.6) : jamais @api.constrains
            # sur un m2m (cache vide à la création).
            if 'box_ids' in vals:
                record.invalidate_recordset(['box_ids'])
                for box in record.box_ids:
                    if box.property_id.id != record.property_id.id:
                        raise ValidationError(_(
                            'Le carton « %(code)s » n’appartient pas à '
                            'la propriété de la visite « %(name)s ».',
                            code=box.code, name=record.name))
            # Checklist par défaut générée uniquement si aucune ligne
            # n'est fournie dans les valeurs.
            if not vals.get('checklist_line_ids'):
                descriptions = DEFAULT_CHECKLIST.get(
                    vals.get('visit_type') or record.visit_type, [])
                for index, description in enumerate(descriptions):
                    line_vals.append({
                        'visit_id': record.id,
                        'company_id': record.company_id.id,
                        'sequence': 10 * (index + 1),
                        'description': description,
                        'is_required': True,
                        'is_done': False,
                    })
        if line_vals:
            self.env['hl.visit.checklist.line'].create(line_vals)
        return records

    @api.depends('date_planned')
    def _compute_date_stop(self):
        for record in self:
            record.date_stop = (
                record.date_planned + timedelta(hours=1)
                if record.date_planned else False)

    @api.depends('checklist_line_ids.is_done', 'checklist_line_ids.is_required')
    def _compute_checklist_counts(self):
        for record in self:
            required = record.checklist_line_ids.filtered('is_required')
            record.checklist_required_count = len(required)
            record.checklist_required_done_count = len(
                required.filtered('is_done'))

    def write(self, vals):
        check_access_guard(self, 'write')
        locked_fields = {
            'contract_id', 'visit_type', 'date_planned', 'team_ids', 'box_ids',
        }
        touched_locked = locked_fields.intersection(vals)
        for record in self:
            if record.state == 'done':
                if touched_locked:
                    raise ValidationError(_(
                        'La visite « %(name)s » est clôturée : les '
                        'champs %(fields)s ne sont plus modifiables.',
                        name=record.name,
                        fields=', '.join(sorted(touched_locked))))
                if vals.get('state') and vals['state'] != 'done':
                    raise ValidationError(_(
                        'Une visite clôturée ne se rouvre pas : créez '
                        'une nouvelle visite.'))
        result = super().write(vals)
        # Contrôle m2m post-écriture (§13.6), après invalidation du cache.
        if 'box_ids' in vals:
            for record in self:
                record.invalidate_recordset(['box_ids'])
                for box in record.box_ids:
                    if box.property_id.id != record.property_id.id:
                        raise ValidationError(_(
                            'Le carton « %(code)s » n’appartient pas à '
                            'la propriété de la visite « %(name)s ».',
                            code=box.code, name=record.name))
        return result

    def unlink(self):
        check_access_guard(self, 'unlink')
        for record in self:
            if record.state not in ('planned', 'cancelled'):
                raise ValidationError(_(
                    'Seule une visite planifiée ou annulée peut être '
                    'supprimée (« %(name)s »).', name=record.name))
            if record.storage_move_ids:
                raise ValidationError(_(
                    'La visite « %(name)s » a des mouvements de '
                    'stockage : elle ne peut pas être supprimée.',
                    name=record.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Boutons cartons (§14.3) : explicites et idempotents, jamais
    # automatiques aux clôtures.
    # ------------------------------------------------------------------
    def action_issue_boxes(self):
        self.ensure_one()
        if self.state != 'planned':
            raise UserError(_(
                'Les cartons ne peuvent sortir que pour une visite '
                'planifiée.'))
        if self.visit_type != 'installation':
            raise UserError(_(
                'La sortie des cartons concerne uniquement les visites '
                'de pose.'))
        move_model = self.env['hl.storage_move']
        location = _('Site client — %(property)s',
                     property=self.property_id.name)
        for box in self.box_ids:
            if not self.storage_move_ids.filtered(
                    lambda move, b=box: move.box_id.id == b.id
                    and move.move_type == 'out'):
                move_model.create_visit_move(
                    box, self, 'out', location, _('Sortie pose'))
        return True

    def action_receive_boxes(self):
        self.ensure_one()
        if self.state != 'planned':
            raise UserError(_(
                'Les cartons ne peuvent rentrer que pour une visite '
                'planifiée.'))
        if self.visit_type != 'removal':
            raise UserError(_(
                'La rentrée des cartons concerne uniquement les visites '
                'de démontage.'))
        remaining = self.box_ids.filtered(
            lambda box: not self.storage_move_ids.filtered(
                lambda move, b=box: move.box_id.id == b.id
                and move.move_type == 'in'))
        if remaining and not (self.receipt_location or '').strip():
            raise ValidationError(_(
                'Saisissez l’emplacement de rangement avant de rentrer '
                'les cartons %(codes)s.',
                codes=', '.join(remaining.mapped('code'))))
        move_model = self.env['hl.storage_move']
        for box in remaining:
            move_model.create_visit_move(
                box, self, 'in', self.receipt_location,
                _('Retour démontage'))
        return True

    # ------------------------------------------------------------------
    # Clôture (§14.2)
    # ------------------------------------------------------------------
    def action_done(self):
        for record in self:
            if record.state != 'planned':
                raise UserError(_(
                    'Seule une visite planifiée peut être clôturée '
                    '(« %(name)s »).', name=record.name))
            if not record.team_ids:
                raise ValidationError(_(
                    'Équipe requise pour clôturer la visite '
                    '« %(name)s ».', name=record.name))
            missing_lines = record.checklist_line_ids.filtered(
                lambda line: line.is_required and not line.is_done)
            if missing_lines:
                raise ValidationError(_(
                    'Checklist incomplète sur « %(name)s » : cochez '
                    '%(lines)s.',
                    name=record.name,
                    lines=', '.join(missing_lines.mapped('description'))))
            if record.visit_type == 'installation':
                not_issued = record.box_ids.filtered(
                    lambda box: not record.storage_move_ids.filtered(
                        lambda move, b=box: move.box_id.id == b.id
                        and move.move_type == 'out'))
                if not_issued:
                    raise ValidationError(_(
                        'Cartons non sortis du stock pour la pose '
                        '%(name)s : %(codes)s (action « Sortir les '
                        'cartons »).', name=record.name,
                        codes=', '.join(not_issued.mapped('code'))))
                if not (record.client_signed_by_name or '').strip():
                    raise ValidationError(_(
                        'Saisissez le nom du client signataire avant '
                        'de clôturer la pose « %(name)s ».',
                        name=record.name))
            elif record.visit_type == 'removal':
                missing_boxes = record.box_ids.filtered(
                    lambda box: not record.storage_move_ids.filtered(
                        lambda move, b=box: move.box_id.id == b.id
                        and move.move_type == 'in'))
                motif = (record.discrepancy_reason or '').strip()
                if missing_boxes and not motif:
                    raise ValidationError(_(
                        'Cartons manquants au démontage %(name)s : '
                        '%(codes)s — saisissez un motif d’écart.',
                        name=record.name,
                        codes=', '.join(missing_boxes.mapped('code'))))
                if not (record.client_signed_by_name or '').strip():
                    raise ValidationError(_(
                        'Saisissez le nom du client signataire avant '
                        'de clôturer le démontage « %(name)s ».',
                        name=record.name))
                if motif and not (
                        record.contract_id.discrepancy_reason or '').strip():
                    # sudo() ciblé sur ce seul champ : le technicien,
                    # légitime à clôturer sa visite, n'a aucun droit
                    # d'écriture direct sur le contrat (§21, AT-07).
                    record.contract_id.sudo().write(
                        {'discrepancy_reason': motif})
            now = fields.Datetime.now()
            record.write({
                'state': 'done',
                'date_done': record.date_done or now,
                'signed_by_user_id': self.env.user.id,
                'client_signed_at': (
                    record.client_signed_at
                    or (now if (record.client_signed_by_name or '').strip()
                        else False)),
            })
            if (record.visit_type == 'installation'
                    and record.contract_id.state == 'confirmed'):
                # sudo() ciblé sur ce seul champ : voir le commentaire
                # ci-dessus (transition interne déclenchée par la
                # clôture de la pose d'un technicien).
                record.contract_id.sudo().write({'state': 'in_progress'})
        return True

    def action_cancel(self):
        for record in self:
            if record.state == 'done':
                raise UserError(_(
                    'Une visite clôturée ne peut pas être annulée '
                    '(« %(name)s »).', name=record.name))
            if record.state != 'planned':
                raise UserError(_(
                    'Seule une visite planifiée peut être annulée '
                    '(« %(name)s »).', name=record.name))
            record.write({'state': 'cancelled'})
        return True

    # ------------------------------------------------------------------
    # Cron démontage dépassé (§17.3) : alerte activité sur le contrat
    # ------------------------------------------------------------------
    @api.model
    def _cron_overdue_removal_alert(self):
        overdue = self.search([
            ('visit_type', '=', 'removal'),
            ('state', '=', 'planned'),
            ('date_planned', '<', fields.Datetime.now()),
            ('contract_id.state', 'in', ('confirmed', 'in_progress')),
        ])
        today = fields.Date.today()
        for visit in overdue:
            contract = visit.contract_id
            summary = _(
                '[Démontage dépassé] %(name)s — prévu %(date)s',
                name=contract.name, date=visit.date_planned)
            contract._schedule_activity(summary, today)
        return True


class HlVisitChecklistLine(models.Model):
    _name = 'hl.visit.checklist.line'
    _description = 'Ligne de checklist de visite'
    _order = 'sequence, id'

    visit_id = fields.Many2one(
        'hl.visit', required=True, ondelete='cascade', index=True,
        check_company=True, string='Visite')
    company_id = fields.Many2one(
        'res.company', ondelete='restrict', index=True, string='Société')
    sequence = fields.Integer(default=10)
    description = fields.Char(required=True)
    is_required = fields.Boolean(default=True, string='Requise')
    is_done = fields.Boolean(default=False, string='Cochée')
    completed_by_id = fields.Many2one(
        'res.users', ondelete='set null', string='Cochée par')
    completed_at = fields.Datetime(string='Cochée le')
    notes = fields.Char(string='Notes')

    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(self.env, vals_list, 'visit_id', 'hl.visit')
        for vals in vals_list:
            if vals.get('is_done'):
                if not vals.get('completed_by_id'):
                    vals['completed_by_id'] = self.env.user.id
                if not vals.get('completed_at'):
                    vals['completed_at'] = fields.Datetime.now()
        return super().create(vals_list)

    def write(self, vals):
        check_access_guard(self, 'write')
        for record in self:
            if record.visit_id.state == 'done':
                raise ValidationError(_(
                    'La checklist d’une visite clôturée est verrouillée.'))
        if 'is_done' in vals:
            vals = dict(vals)
            if vals.get('is_done'):
                if not vals.get('completed_by_id'):
                    vals['completed_by_id'] = self.env.user.id
                if not vals.get('completed_at'):
                    vals['completed_at'] = fields.Datetime.now()
            else:
                vals['completed_by_id'] = False
                vals['completed_at'] = False
        return super().write(vals)

    def unlink(self):
        check_access_guard(self, 'unlink')
        for record in self:
            if record.visit_id.state == 'done':
                raise ValidationError(_(
                    'La checklist d’une visite clôturée est verrouillée.'))
        return super().unlink()

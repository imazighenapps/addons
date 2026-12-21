# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .concrete_utils import (
    check_booking_overlaps, ref_id, to_datetime,
)

_OVERLAP_FIELDS = (
    'scheduled_start', 'scheduled_end', 'pump_id', 'operator_id', 'state')
_SIGNED_LOCKED_FIELDS = frozenset([
    'partner_id', 'site_name', 'site_address', 'scheduled_start',
    'scheduled_end', 'pump_id', 'operator_id'])


class ConcreteBooking(models.Model):
    _name = 'concrete.booking'
    _description = 'Booking chantier pompe béton'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'scheduled_start desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Référence', required=True, readonly=True, copy=False,
        index=True,
        help='Séquence concrete.booking (CPB/année/numéro).')
    partner_id = fields.Many2one(
        'res.partner', string='Client BTP', required=True,
        ondelete='restrict', index=True, check_company=False,
        help='Client facturé (partenaire partagé accepté).')
    site_name = fields.Char(string='Nom du chantier', required=True)
    site_address = fields.Text(
        string='Adresse du chantier', required=True)
    scheduled_start = fields.Datetime(
        string='Début prévu', required=True, index=True)
    scheduled_end = fields.Datetime(
        string='Fin prévue', required=True, index=True,
        help='Vue calendrier : date_start=scheduled_start, '
             'date_stop=scheduled_end.')
    estimated_volume_m3 = fields.Float(
        string='Volume estimé (m³)', required=True, default=0.0,
        digits=(16, 2), help='> 0 exigé à la confirmation.')
    estimated_flow_m3h = fields.Float(
        string='Débit estimé (m³/h)', default=0.0, digits=(16, 2))
    access_notes = fields.Text(string='Notes d\'accès')
    # check_company=False on purpose: the company match is enforced
    # by _check_pump_company below with a business ValidationError,
    # where the ORM check_company would raise a raw ValueError.
    pump_id = fields.Many2one(
        'concrete.pump', string='Pompe', ondelete='restrict',
        index=True, check_company=False,
        help='Optionnel en brouillon, requis à la confirmation.')
    operator_id = fields.Many2one(
        'res.users', string='Opérateur', ondelete='restrict',
        index=True, check_company=False,
        domain="[('share', '=', False)]",
        help='Optionnel en brouillon, requis à la confirmation.')
    state = fields.Selection(
        [('draft', 'Brouillon'), ('confirmed', 'Confirmé'),
         ('completed', 'Terminé'), ('cancelled', 'Annulé')],
        string='État', required=True, default='draft', tracking=True,
        index=True)
    intervention_ids = fields.One2many(
        'concrete.intervention', 'booking_id',
        string='Ticket d\'intervention', readonly=True,
        help='Au plus un ticket par booking (unicité SQL).')
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')

    _sql_constraints = [
        ('booking_name_unique', 'UNIQUE(name)',
         'Cette référence de booking existe déjà.'),
        ('booking_end_after_start',
         'CHECK(scheduled_end > scheduled_start)',
         'La fin prévue doit être postérieure au début prévu.'),
        ('booking_non_negative',
         'CHECK(estimated_volume_m3 >= 0 '
         'AND estimated_flow_m3h >= 0)',
         'Les volumes/débits estimés ne peuvent pas être négatifs.'),
    ]

    # ------------------------------------------------------------------
    # Anti-overlap guards (§4.4): pre-create / pre-write, before
    # super(), with resource locking.  The @api.constrains below is
    # the second layer for internal write paths.
    # ------------------------------------------------------------------
    def _create_candidates(self, vals_list):
        candidates = []
        for vals in vals_list:
            state = vals.get('state') or 'draft'
            if state != 'confirmed':
                continue
            pump_id = ref_id(vals.get('pump_id'))
            operator_id = ref_id(vals.get('operator_id'))
            if not pump_id:
                raise ValidationError(_(
                    'Un booking confirmé exige une pompe affectée.'))
            if not operator_id:
                raise ValidationError(_(
                    'Un booking confirmé exige un opérateur affecté.'))
            candidates.append({
                'scheduled_start': to_datetime(
                    vals.get('scheduled_start')),
                'scheduled_end': to_datetime(
                    vals.get('scheduled_end')),
                'pump_id': pump_id,
                'operator_id': operator_id,
                'exclude_ids': (),
                'label': vals.get('name') or _('nouveau booking'),
            })
        return candidates

    def _write_candidates(self, vals):
        """Merged (vals over current) candidates for records whose
        final state is confirmed and whose overlap-relevant fields
        are being written (§4.4.2)."""
        if not any(field_name in vals for field_name in _OVERLAP_FIELDS):
            return []
        candidates = []
        for booking in self:
            final_state = vals.get('state', booking.state)
            if final_state != 'confirmed':
                continue
            start = to_datetime(vals.get(
                'scheduled_start', booking.scheduled_start))
            end = to_datetime(vals.get(
                'scheduled_end', booking.scheduled_end))
            pump_id = ref_id(vals['pump_id']) if 'pump_id' in vals \
                else booking.pump_id.id
            operator_id = ref_id(vals['operator_id']) \
                if 'operator_id' in vals else booking.operator_id.id
            if not pump_id:
                raise ValidationError(_(
                    'Le booking %(name)s confirmé exige une pompe '
                    'affectée.', name=booking.name))
            if not operator_id:
                raise ValidationError(_(
                    'Le booking %(name)s confirmé exige un opérateur '
                    'affecté.', name=booking.name))
            candidates.append({
                'scheduled_start': start,
                'scheduled_end': end,
                'pump_id': pump_id,
                'operator_id': operator_id,
                'exclude_ids': tuple(self.ids),
                'label': booking.name,
            })
        return candidates

    def _check_signed_booking_lock(self, vals):
        """A booking with a signed ticket cannot have its commercial
        or scheduling fields rewritten (§5.3).  Read-only existence
        check in sudo so record rules never weaken the lock."""
        touched = _SIGNED_LOCKED_FIELDS.intersection(vals)
        if not touched or not self:
            return
        signed_booking_ids = self.env[
            'concrete.intervention'].sudo().search([
                ('booking_id', 'in', self.ids),
                ('state', '=', 'signed')]).mapped('booking_id').ids
        if signed_booking_ids:
            raise ValidationError(_(
                'Booking verrouillé par un ticket signé : champs '
                '%(fields)s non modifiables.',
                fields=', '.join(sorted(touched))))

    @api.model_create_multi
    def create(self, vals_list):
        check_booking_overlaps(
            self.env, self._create_candidates(vals_list))
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'concrete.booking') or '/'
        return super().create(vals_list)

    def write(self, vals):
        self._check_signed_booking_lock(vals)
        check_booking_overlaps(
            self.env, self._write_candidates(vals))
        return super().write(vals)

    def unlink(self):
        # (1) Access rights first, business guards second (§4.5).
        check_access = getattr(self, 'check_access', None)
        if check_access:
            check_access('unlink')
        else:  # pragma: no cover - older versions fallback
            self.check_access_rights('unlink')
            self.check_access_rule('unlink')
        for booking in self:
            if booking.intervention_ids:
                raise ValidationError(_(
                    'Le booking %(name)s a un ticket d\'intervention '
                    'lié : suppression refusée.',
                    name=booking.name))
            if booking.state == 'completed':
                raise ValidationError(_(
                    'Le booking terminé %(name)s ne peut pas être '
                    'supprimé.', name=booking.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Constraints (§4.2)
    # ------------------------------------------------------------------
    @api.constrains('scheduled_start', 'scheduled_end')
    def _check_end_after_start(self):
        for booking in self:
            if booking.scheduled_start and booking.scheduled_end \
                    and booking.scheduled_end \
                    <= booking.scheduled_start:
                raise ValidationError(_(
                    'La fin prévue du booking %(name)s doit être '
                    'postérieure au début prévu.',
                    name=booking.name))

    @api.constrains('estimated_volume_m3', 'estimated_flow_m3h')
    def _check_non_negative(self):
        for booking in self:
            if (booking.estimated_volume_m3 or 0) < 0 \
                    or (booking.estimated_flow_m3h or 0) < 0:
                raise ValidationError(_(
                    'Les volumes/débits estimés ne peuvent pas être '
                    'négatifs.'))

    @api.constrains('pump_id', 'company_id')
    def _check_pump_company(self):
        for booking in self:
            if booking.pump_id and booking.company_id \
                    and booking.pump_id.company_id != booking.company_id:
                raise ValidationError(_(
                    'La pompe %(pump)s appartient à une autre société '
                    'que le booking %(name)s.',
                    pump=booking.pump_id.name, name=booking.name))

    @api.constrains(
        'scheduled_start', 'scheduled_end', 'pump_id', 'operator_id',
        'state')
    def _check_no_overlap(self):
        candidates = []
        for booking in self:
            if booking.state != 'confirmed':
                continue
            candidates.append({
                'scheduled_start': booking.scheduled_start,
                'scheduled_end': booking.scheduled_end,
                'pump_id': booking.pump_id.id,
                'operator_id': booking.operator_id.id,
                'exclude_ids': (booking.id,),
                'label': booking.name,
            })
        check_booking_overlaps(self.env, candidates)

    # ------------------------------------------------------------------
    # Workflow (§5.1)
    # ------------------------------------------------------------------
    def action_confirm(self):
        for booking in self:
            if booking.state != 'draft':
                raise ValidationError(_(
                    'Seul un booking brouillon peut être confirmé '
                    '(%(name)s est « %(state)s »).',
                    name=booking.name, state=booking.state))
            if not booking.pump_id:
                raise ValidationError(_(
                    'Confirmation impossible : aucune pompe '
                    'affectée au booking %(name)s.',
                    name=booking.name))
            if not booking.operator_id:
                raise ValidationError(_(
                    'Confirmation impossible : aucun opérateur '
                    'affecté au booking %(name)s.',
                    name=booking.name))
            if booking.scheduled_end <= booking.scheduled_start:
                raise ValidationError(_(
                    'Confirmation impossible : la fin prévue doit '
                    'être postérieure au début prévu.'))
            if (booking.estimated_volume_m3 or 0) <= 0:
                raise ValidationError(_(
                    'Confirmation impossible : volume estimé > 0 '
                    'exigé pour le booking %(name)s.',
                    name=booking.name))
            if booking.pump_id.status == 'workshop':
                raise ValidationError(_(
                    'Confirmation impossible : la pompe %(pump)s est '
                    'en atelier.',
                    pump=booking.pump_id.name))
        # The write goes through the overlap guard (§4.4).
        self.write({'state': 'confirmed'})
        return True

    def action_cancel(self):
        for booking in self:
            if booking.state in ('completed', 'cancelled'):
                raise ValidationError(_(
                    'Annulation impossible pour le booking '
                    '%(name)s déjà « %(state)s ».',
                    name=booking.name, state=booking.state))
            if booking.intervention_ids:
                raise ValidationError(_(
                    'Annulation impossible : le booking %(name)s a '
                    'un ticket d\'intervention lié.',
                    name=booking.name))
        self.write({'state': 'cancelled'})
        return True

    def action_back_to_draft(self):
        for booking in self:
            if booking.state != 'cancelled':
                raise ValidationError(_(
                    'Retour en brouillon impossible : le booking '
                    '%(name)s est « %(state)s » (seul un booking '
                    'annulé peut revenir en brouillon).',
                    name=booking.name, state=booking.state))
        self.write({'state': 'draft'})
        return True

    def action_complete(self):
        for booking in self:
            if not booking.intervention_ids.filtered(
                    lambda ticket: ticket.state == 'signed'):
                raise ValidationError(_(
                    'Achèvement impossible : aucun ticket signé lié '
                    'au booking %(name)s.',
                    name=booking.name))
        self.write({'state': 'completed'})
        return True

    def action_create_intervention(self):
        self.ensure_one()
        if self.state != 'confirmed':
            raise ValidationError(_(
                'Ticket créable uniquement sur un booking confirmé.'))
        if self.intervention_ids:
            raise ValidationError(_(
                'Le booking %(name)s a déjà son ticket '
                'd\'intervention.', name=self.name))
        ticket = self.env['concrete.intervention'].create({
            'booking_id': self.id,
            # company_id hérité du booking dans create() du ticket.
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ticket d\'intervention'),
            'res_model': 'concrete.intervention',
            'res_id': ticket.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }

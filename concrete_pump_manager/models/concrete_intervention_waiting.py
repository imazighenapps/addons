# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .concrete_utils import ref_id, to_datetime


class ConcreteInterventionWaiting(models.Model):
    """Waiting segment of an intervention ticket.

    Line model: no ``company_id`` of its own (isolation comes from
    the parent ticket, §3.4/§6.3) and no mail.thread — the parent
    carries the chatter, per house line-model convention.
    """
    _name = 'concrete.intervention.waiting'
    _description = 'Segment d\'attente (ticket)'
    _order = 'start_datetime, id'

    intervention_id = fields.Many2one(
        'concrete.intervention', string='Ticket', required=True,
        ondelete='cascade', index=True, check_company=False)
    start_datetime = fields.Datetime(
        string='Début d\'attente', required=True)
    end_datetime = fields.Datetime(
        string='Fin d\'attente', required=True)
    duration_hours = fields.Float(
        string='Durée (h)', compute='_compute_duration_hours',
        store=True, readonly=True, digits=(16, 4))
    cause = fields.Selection(
        [('site', 'Chantier/client'), ('weather', 'Météo'),
         ('breakdown', 'Panne'), ('other', 'Autre')],
        string='Cause', required=True,
        help='Une ligne n\'existe que pour un segment d\'attente : '
             'la cause est toujours obligatoire.')
    note = fields.Text(string='Note')

    _sql_constraints = [
        ('waiting_end_after_start',
         'CHECK(end_datetime >= start_datetime)',
         'La fin du segment d\'attente doit être postérieure ou '
         'égale à son début.'),
    ]

    @api.depends('start_datetime', 'end_datetime')
    def _compute_duration_hours(self):
        for line in self:
            if line.start_datetime and line.end_datetime:
                delta = line.end_datetime - line.start_datetime
                line.duration_hours = delta.total_seconds() / 3600.0
            else:
                line.duration_hours = 0.0

    # ------------------------------------------------------------------
    # Guards: signed parent lock, sibling overlap, timeline
    # inclusion — checked before super() so the business message
    # wins over the SQL CHECK (§4.3.5).
    # ------------------------------------------------------------------
    def _validate_candidate(self, intervention, start, end,
                            exclude_id=False):
        if intervention and intervention.state == 'signed':
            raise ValidationError(_(
                'Segments verrouillés : le ticket %(name)s est signé.',
                name=intervention.name))
        if not intervention or not start or not end:
            return
        if end < start:
            raise ValidationError(_(
                'Segment d\'attente invalide : fin avant le début.'))
        parent = intervention
        if parent.pumping_start and start < parent.pumping_start:
            raise ValidationError(_(
                'Segment d\'attente hors timeline : début avant le '
                'début de pompage du ticket %(name)s.',
                name=parent.name))
        if parent.pumping_end and end > parent.pumping_end:
            raise ValidationError(_(
                'Segment d\'attente hors timeline : fin après la '
                'fin de pompage du ticket %(name)s.',
                name=parent.name))
        siblings = parent.waiting_line_ids.filtered(
            lambda line: line.id != exclude_id)
        for sibling in siblings:
            if start < sibling.end_datetime \
                    and sibling.start_datetime < end:
                raise ValidationError(_(
                    'Segments d\'attente qui se chevauchent sur le '
                    'ticket %(name)s (%(s1)s–%(s2)s contre '
                    '%(o1)s–%(o2)s).',
                    name=parent.name,
                    s1=fields.Datetime.to_string(start),
                    s2=fields.Datetime.to_string(end),
                    o1=fields.Datetime.to_string(
                        sibling.start_datetime),
                    o2=fields.Datetime.to_string(
                        sibling.end_datetime)))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            intervention = self.env['concrete.intervention'].browse(
                ref_id(vals.get('intervention_id')))
            self._validate_candidate(
                intervention or False,
                to_datetime(vals.get('start_datetime')),
                to_datetime(vals.get('end_datetime')))
        return super().create(vals_list)

    def write(self, vals):
        for line in self:
            intervention = self.env['concrete.intervention'].browse(
                ref_id(vals['intervention_id'])
                if 'intervention_id' in vals else line.intervention_id.id)
            if line.intervention_id.state == 'signed' \
                    or (intervention and intervention.state == 'signed'):
                raise ValidationError(_(
                    'Segments verrouillés : le ticket %(name)s est '
                    'signé.',
                    name=(intervention or line.intervention_id).name))
            self._validate_candidate(
                intervention or False,
                to_datetime(vals.get('start_datetime',
                                     line.start_datetime)),
                to_datetime(vals.get('end_datetime',
                                     line.end_datetime)),
                exclude_id=line.id)
        return super().write(vals)

    def unlink(self):
        # (1) Access rights first (§4.5), signed-parent guard second.
        check_access = getattr(self, 'check_access', None)
        if check_access:
            check_access('unlink')
        else:  # pragma: no cover - older versions fallback
            self.check_access_rights('unlink')
            self.check_access_rule('unlink')
        for line in self:
            if line.intervention_id.state == 'signed':
                raise ValidationError(_(
                    'Suppression refusée : segment du ticket signé '
                    '%(name)s.',
                    name=line.intervention_id.name))
        return super().unlink()

    @api.constrains('start_datetime', 'end_datetime', 'cause')
    def _check_segment(self):
        for line in self:
            if line.start_datetime and line.end_datetime \
                    and line.end_datetime < line.start_datetime:
                raise ValidationError(_(
                    'La fin du segment d\'attente doit être '
                    'postérieure ou égale à son début.'))
            if not (line.cause or '').strip():
                raise ValidationError(_(
                    'La cause du segment d\'attente est obligatoire.'))
            # Double layer: full sibling/timeline validation on the
            # parent (also rechecks the other lines).
            if line.intervention_id:
                line.intervention_id._validate_waiting_segments(
                    exclude_line_id=False)

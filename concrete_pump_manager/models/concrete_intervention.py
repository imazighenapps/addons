# -*- coding: utf-8 -*-
import math
from datetime import timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .concrete_utils import ref_id, schedule_activity

_WEEKEND_DAYS = (5, 6)  # Saturday, Sunday (Python weekday())


class ConcreteIntervention(models.Model):
    _name = 'concrete.intervention'
    _description = 'Ticket d\'intervention pompage béton'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Référence', required=True, readonly=True, copy=False,
        index=True,
        help='Séquence concrete.intervention (CPI/année/numéro).')
    # check_company=False: company equality with the booking is
    # enforced by _check_booking_company (business ValidationError).
    booking_id = fields.Many2one(
        'concrete.booking', string='Booking', required=True,
        ondelete='restrict', index=True, check_company=False,
        help='Une intervention maximum par booking (unicité SQL).')
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')
    partner_id = fields.Many2one(
        'res.partner', string='Client', related='booking_id.partner_id',
        store=False, readonly=True)
    pump_id = fields.Many2one(
        'concrete.pump', string='Pompe', related='booking_id.pump_id',
        store=False, readonly=True)
    operator_id = fields.Many2one(
        'res.users', string='Opérateur',
        related='booking_id.operator_id', store=False, readonly=True)
    site_name = fields.Char(
        string='Chantier', related='booking_id.site_name',
        store=False, readonly=True)
    site_address = fields.Text(
        string='Adresse du chantier',
        related='booking_id.site_address', store=False, readonly=True)

    arrival_time = fields.Datetime(string='Arrivée', index=True)
    pumping_start = fields.Datetime(
        string='Début de pompage', index=True,
        help='Pilote suppléments nuit/week-end et dashboard.')
    pumping_end = fields.Datetime(string='Fin de pompage')
    return_depot_time = fields.Datetime(string='Retour dépôt')
    pumped_volume_m3 = fields.Float(
        string='Volume pompé (m³)', required=True, default=0.0,
        digits=(16, 2),
        help='0 toléré à la signature (déplacement sans pompage).')
    transport_distance_km = fields.Float(
        string='Distance transport A/R (km)', required=True,
        default=0.0, digits=(16, 2),
        help='Distance aller-retour saisie, jamais calculée.')
    cleaning_location = fields.Selection(
        [('depot', 'Dépôt'), ('site', 'Chantier')], string='Nettoyage',
        required=True, default='depot')
    engine_hours_start = fields.Float(
        string='Compteur moteur début (h)', digits=(16, 2),
        help='Couple lié : début et fin ensemble (ou aucun).')
    engine_hours_end = fields.Float(
        string='Compteur moteur fin (h)', digits=(16, 2))
    waiting_line_ids = fields.One2many(
        'concrete.intervention.waiting', 'intervention_id',
        string='Segments d\'attente')
    operator_signature_name = fields.Char(
        string='Signature opérateur (nom saisi)')
    site_signature_name = fields.Char(
        string='Signature chantier/client (nom saisi)')
    operator_signature_at = fields.Datetime(
        string='Signé opérateur le', readonly=True)
    site_signature_at = fields.Datetime(
        string='Signé chantier le', readonly=True)
    state = fields.Selection(
        [('draft', 'Brouillon'), ('signed', 'Signé')],
        string='État', required=True, default='draft', tracking=True,
        index=True,
        help='Irréversible en V1 (pas de unsign).')
    invoice_id = fields.Many2one(
        'account.move', string='Facture brouillon', ondelete='restrict',
        readonly=True,
        help='Brouillon unique généré par action_create_invoice.')
    signed_at = fields.Datetime(string='Signé le', readonly=True)
    signed_by_id = fields.Many2one(
        'res.users', string='Signé par', readonly=True,
        ondelete='restrict')
    signed_pricing_summary = fields.Text(
        string='Résumé tarifaire figé', default='', readonly=True)

    # --- Preview computes (store=False, no search=) -------------------
    calc_real_hours = fields.Float(
        string='Durée réelle (h)', compute='_compute_calc_real_hours',
        readonly=True, digits=(16, 2))
    calc_billable_hours = fields.Float(
        string='Heures facturables',
        compute='_compute_calc_billable_hours', readonly=True,
        digits=(16, 2))
    calc_minimum_applied = fields.Boolean(
        string='Minimum appliqué', compute='_compute_calc_minimum',
        readonly=True)
    calc_waiting_total_hours = fields.Float(
        string='Attente totale (h)',
        compute='_compute_calc_waiting_total', readonly=True,
        digits=(16, 4))
    calc_waiting_billable_hours = fields.Float(
        string='Attente facturable (h)',
        compute='_compute_calc_waiting_billable', readonly=True,
        digits=(16, 2))
    calc_billable_amount = fields.Float(
        string='Montant heures (€)',
        compute='_compute_calc_billable_amount', readonly=True,
        digits=(16, 2))
    calc_waiting_amount = fields.Float(
        string='Montant attente (€)', compute='_compute_calc_waiting_amount',
        readonly=True, digits=(16, 2))
    calc_transport_amount = fields.Float(
        string='Montant transport (€)',
        compute='_compute_calc_transport_amount', readonly=True,
        digits=(16, 2))
    calc_cleaning_amount = fields.Float(
        string='Montant nettoyage (€)',
        compute='_compute_calc_cleaning_amount', readonly=True,
        digits=(16, 2))
    calc_surcharge_kind = fields.Char(
        string='Supplément', compute='_compute_calc_surcharge',
        readonly=True, help="'' / 'night' / 'weekend'.")
    calc_surcharge_pct = fields.Float(
        string='Supplément (%)', compute='_compute_calc_surcharge',
        readonly=True, digits=(16, 2))
    calc_surcharge_amount = fields.Float(
        string='Montant supplément (€)',
        compute='_compute_calc_surcharge_amount', readonly=True,
        digits=(16, 2))
    calc_total_amount = fields.Float(
        string='Total calculé (€)', compute='_compute_calc_total',
        readonly=True, digits=(16, 2))
    final_pricing_summary = fields.Text(
        string='Résumé tarifaire', compute='_compute_final_summary',
        readonly=True)

    # --- Final (signed snapshot or live calc) -------------------------
    final_billable_hours = fields.Float(
        string='Heures facturées finales',
        compute='_compute_final_billable_hours', readonly=True,
        digits=(16, 2))
    final_waiting_billable_hours = fields.Float(
        string='Attente facturée finale (h)',
        compute='_compute_final_waiting_hours', readonly=True,
        digits=(16, 2))
    final_billable_amount = fields.Float(
        string='Montant heures final (€)',
        compute='_compute_final_billable_amount', readonly=True,
        digits=(16, 2))
    final_waiting_amount = fields.Float(
        string='Montant attente final (€)',
        compute='_compute_final_waiting_amount', readonly=True,
        digits=(16, 2))
    final_transport_amount = fields.Float(
        string='Montant transport final (€)',
        compute='_compute_final_transport_amount', readonly=True,
        digits=(16, 2))
    final_cleaning_amount = fields.Float(
        string='Montant nettoyage final (€)',
        compute='_compute_final_cleaning_amount', readonly=True,
        digits=(16, 2))
    final_surcharge_amount = fields.Float(
        string='Montant supplément final (€)',
        compute='_compute_final_surcharge_amount', readonly=True,
        digits=(16, 2))
    final_surcharge_kind = fields.Char(
        string='Supplément final', compute='_compute_final_surcharge_kind',
        readonly=True)
    final_surcharge_pct = fields.Float(
        string='Supplément final (%)',
        compute='_compute_final_surcharge_pct', readonly=True,
        digits=(16, 2))
    final_total_amount = fields.Float(
        string='Total final (€)', compute='_compute_final_total_amount',
        readonly=True, digits=(16, 2))

    # --- Snapshots frozen at signature (store=True, readonly) ---------
    signed_billable_hours = fields.Float(
        string='Heures facturées (figé)', store=True, default=0.0,
        readonly=True, digits=(16, 2))
    signed_waiting_billable_hours = fields.Float(
        string='Attente facturée (figé) (h)', store=True, default=0.0,
        readonly=True, digits=(16, 2))
    signed_billable_amount = fields.Float(
        string='Montant heures (figé) (€)', store=True, default=0.0,
        readonly=True, digits=(16, 2))
    signed_waiting_amount = fields.Float(
        string='Montant attente (figé) (€)', store=True, default=0.0,
        readonly=True, digits=(16, 2))
    signed_transport_amount = fields.Float(
        string='Montant transport (figé) (€)', store=True, default=0.0,
        readonly=True, digits=(16, 2))
    signed_cleaning_amount = fields.Float(
        string='Montant nettoyage (figé) (€)', store=True, default=0.0,
        readonly=True, digits=(16, 2))
    signed_surcharge_amount = fields.Float(
        string='Montant supplément (figé) (€)', store=True, default=0.0,
        readonly=True, digits=(16, 2))
    signed_total_amount = fields.Float(
        string='Total (figé) (€)', store=True, default=0.0,
        readonly=True, digits=(16, 2))
    signed_surcharge_kind = fields.Char(
        string='Supplément (figé)', store=True, default='',
        readonly=True)
    signed_surcharge_pct = fields.Float(
        string='Supplément (figé) (%)', store=True, default=0.0,
        readonly=True, digits=(16, 2))

    _sql_constraints = [
        ('intervention_name_unique', 'UNIQUE(name)',
         'Cette référence de ticket existe déjà.'),
        ('intervention_one_per_booking', 'UNIQUE(booking_id)',
         'Ce booking a déjà un ticket d\'intervention.'),
        ('intervention_non_negative',
         'CHECK(pumped_volume_m3 >= 0 AND transport_distance_km >= 0 '
         'AND (engine_hours_start IS NULL OR engine_hours_start >= 0) '
         'AND (engine_hours_end IS NULL OR engine_hours_end >= 0))',
         'Volumes, distances et compteurs ne peuvent pas être '
         'négatifs.'),
        ('intervention_engine_pair',
         'CHECK((engine_hours_start IS NULL) '
         '= (engine_hours_end IS NULL))',
         'Les compteurs moteur début/fin doivent être renseignés '
         'ensemble (ou aucun).'),
        ('intervention_timeline_order',
         'CHECK('
         '(arrival_time IS NULL OR pumping_start IS NULL '
         'OR arrival_time <= pumping_start) '
         'AND (pumping_start IS NULL OR pumping_end IS NULL '
         'OR pumping_start <= pumping_end) '
         'AND (pumping_end IS NULL OR return_depot_time IS NULL '
         'OR pumping_end <= return_depot_time))',
         'La timeline doit être chronologique '
         '(arrivée ≤ pompage ≤ retour dépôt).'),
    ]

    # ------------------------------------------------------------------
    # Pre-create / pre-write guards (§4.3.3/§4.3.4)
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            booking_id = ref_id(vals.get('booking_id'))
            booking = self.env['concrete.booking'].browse(booking_id) \
                if booking_id else False
            if booking:
                # company_id inherited from the booking when the
                # caller did not supply one (parent-company rule).
                if not vals.get('company_id'):
                    vals['company_id'] = booking.company_id.id
                # sudo(): existence only — the one-ticket rule must
                # fire before the SQL UNIQUE with a business message,
                # even for records hidden by visibility rules.
                existing = self.sudo().search([
                    ('booking_id', '=', booking.id)], limit=1)
                if existing:
                    raise ValidationError(_(
                        'Le booking %(name)s a déjà un ticket '
                        'd\'intervention (%(ticket)s).',
                        name=booking.name, ticket=existing.name))
                if booking.state == 'confirmed' and booking.pump_id \
                        and booking.pump_id.status == 'workshop':
                    raise ValidationError(_(
                        'Création de ticket refusée : la pompe '
                        '%(pump)s du booking confirmé %(name)s est '
                        'en atelier.',
                        pump=booking.pump_id.name, name=booking.name))
            if not vals.get('name') or vals.get('name') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'concrete.intervention') or '/'
        tickets = super().create(vals_list)
        # Post-create effect (§5.2): first ticket on a confirmed
        # booking moves an available pump to on_job.  sudo(): the
        # operator signing field tickets has no write right on
        # concrete.pump (access matrix §6.2); this derived effect is
        # system-owned and touches only the status field.
        for ticket in tickets:
            booking = ticket.booking_id
            pump = booking.pump_id
            if booking.state == 'confirmed' and pump \
                    and pump.status == 'available':
                pump.sudo().write({'status': 'on_job'})
        return tickets

    def write(self, vals):
        # Signed lock (§5.3): only invoice_id may be written on a
        # signed ticket, and only by the invoicing system path.
        signed = self.filtered(lambda ticket: ticket.state == 'signed')
        illegal = set(vals) - {'invoice_id'}
        if signed and illegal:
            raise ValidationError(_(
                'Ticket signé verrouillé : modification refusée '
                '(champs %(fields)s). Corriger un ticket signé '
                'relève de l\'avoir comptable, hors module.',
                fields=', '.join(sorted(illegal))))
        return super().write(vals)

    def unlink(self):
        # (1) Access rights first (§4.5), signed guard second.
        check_access = getattr(self, 'check_access', None)
        if check_access:
            check_access('unlink')
        else:  # pragma: no cover - older versions fallback
            self.check_access_rights('unlink')
            self.check_access_rule('unlink')
        for ticket in self:
            if ticket.state == 'signed':
                raise ValidationError(_(
                    'Le ticket signé %(name)s ne peut pas être '
                    'supprimé.', name=ticket.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Constraints (§4.2)
    # ------------------------------------------------------------------
    @api.constrains('booking_id', 'company_id')
    def _check_booking_company(self):
        for ticket in self:
            if ticket.booking_id and ticket.company_id \
                    and ticket.booking_id.company_id \
                    != ticket.company_id:
                raise ValidationError(_(
                    'La société du ticket %(name)s doit égaler celle '
                    'du booking %(booking)s.',
                    name=ticket.name, booking=ticket.booking_id.name))

    @api.constrains('booking_id')
    def _check_one_per_booking(self):
        for ticket in self:
            if not ticket.booking_id:
                continue
            # sudo(): existence only (see create guard rationale).
            other = self.sudo().search([
                ('booking_id', '=', ticket.booking_id.id),
                ('id', '!=', ticket.id)], limit=1)
            if other:
                raise ValidationError(_(
                    'Le booking %(name)s a déjà un ticket '
                    'd\'intervention (%(ticket)s).',
                    name=ticket.booking_id.name, ticket=other.name))

    @api.constrains('arrival_time', 'pumping_start', 'pumping_end',
                    'return_depot_time')
    def _check_timeline(self):
        for ticket in self:
            bounds = [
                ('arrival_time', ticket.arrival_time),
                ('pumping_start', ticket.pumping_start),
                ('pumping_end', ticket.pumping_end),
                ('return_depot_time', ticket.return_depot_time),
            ]
            present = [(label, value) for label, value in bounds
                       if value]
            for (label_a, value_a), (label_b, value_b) in zip(
                    present, present[1:]):
                if value_b < value_a:
                    raise ValidationError(_(
                        'Timeline non chronologique sur le ticket '
                        '%(name)s : %(a)s doit précéder %(b)s.',
                        name=ticket.name, a=label_a, b=label_b))

    @api.constrains('engine_hours_start', 'engine_hours_end')
    def _check_engine_pair(self):
        # Ordering only here: a draft may carry the start counter
        # alone (demo §11.1 B-courant does), and unset floats read
        # back 0.0 so the SQL NULL-pair CHECK cannot distinguish
        # filled/empty either.  The strict both-or-none pair is
        # enforced at signature time in action_sign (§5.3 gates).
        for ticket in self:
            if ticket.engine_hours_start and ticket.engine_hours_end \
                    and ticket.engine_hours_end \
                    < ticket.engine_hours_start:
                raise ValidationError(_(
                    'Compteur moteur fin < début sur le ticket '
                    '%(name)s.', name=ticket.name))

    def _validate_waiting_segments(self, exclude_line_id=False):
        """Overlap + timeline inclusion of every waiting segment of
        a ticket (shared by ticket and line constraints)."""
        for ticket in self:
            lines = ticket.waiting_line_ids.sorted(
                key=lambda line: (line.start_datetime or '', line.id))
            for line in lines:
                if ticket.pumping_start and line.start_datetime \
                        and line.start_datetime < ticket.pumping_start:
                    raise ValidationError(_(
                        'Segment d\'attente hors timeline sur le '
                        'ticket %(name)s : avant le début de '
                        'pompage.', name=ticket.name))
                if ticket.pumping_end and line.end_datetime \
                        and line.end_datetime > ticket.pumping_end:
                    raise ValidationError(_(
                        'Segment d\'attente hors timeline sur le '
                        'ticket %(name)s : après la fin de pompage.',
                        name=ticket.name))
            for index, first in enumerate(lines):
                for second in lines[index + 1:]:
                    if first.start_datetime \
                            and first.end_datetime \
                            and second.start_datetime \
                            and second.end_datetime \
                            and first.start_datetime \
                            < second.end_datetime \
                            and second.start_datetime \
                            < first.end_datetime:
                        raise ValidationError(_(
                            'Segments d\'attente qui se chevauchent '
                            'sur le ticket %(name)s.',
                            name=ticket.name))

    @api.constrains('waiting_line_ids', 'pumping_start', 'pumping_end')
    def _check_waiting_segments(self):
        self._validate_waiting_segments()

    @api.constrains(
        'state', 'operator_signature_name', 'site_signature_name',
        'arrival_time', 'pumping_start', 'pumping_end',
        'return_depot_time', 'pumped_volume_m3',
        'engine_hours_start', 'engine_hours_end')
    def _check_signed_requirements(self):
        for ticket in self:
            if ticket.state != 'signed':
                continue
            if not (ticket.operator_signature_name or '').strip() \
                    or not (ticket.site_signature_name or '').strip():
                raise ValidationError(_(
                    'Signature impossible : les noms des deux '
                    'signataires (opérateur et chantier) sont '
                    'requis.'))
            missing = []
            for label, value in (
                    ('arrivée', ticket.arrival_time),
                    ('début de pompage', ticket.pumping_start),
                    ('fin de pompage', ticket.pumping_end),
                    ('retour dépôt', ticket.return_depot_time)):
                if not value:
                    missing.append(label)
            if missing:
                raise ValidationError(_(
                    'Signature impossible : timeline incomplète '
                    '(manque : %(fields)s).',
                    fields=', '.join(missing)))
            if ticket.pumping_end <= ticket.pumping_start:
                raise ValidationError(_(
                    'Signature impossible : la fin de pompage doit '
                    'être postérieure au début de pompage.'))

    # ------------------------------------------------------------------
    # Pricing helpers (§7)
    # ------------------------------------------------------------------
    def _get_pump(self):
        return self.booking_id.pump_id if self.booking_id else False

    @staticmethod
    def _rounded_hours(real_hours, step, minimum):
        if not real_hours:
            return 0.0, 0.0
        step = step or 0.25
        rounded = math.ceil(real_hours / step - 1e-9) * step
        return rounded, max(minimum or 0.0, rounded)

    def _get_timezone_name(self):
        """Company timezone (§7.4).  res.company carries no tz field
        on 18/19, so fall back to the operator's tz, then UTC."""
        company = self.company_id
        if company and 'tz' in company._fields:
            tz_name = company.tz
            if tz_name:
                return tz_name
        operator = self.operator_id
        if operator and 'tz' in operator._fields:
            tz_name = operator.tz
            if tz_name:
                return tz_name
        return 'UTC'

    def _surcharge_info(self):
        """Return (kind, pct, tz_name) decided on pumping_start only,
        converted to the company timezone.  No night+weekend
        cumulation: highest pct wins, tie goes to weekend."""
        tz_name = self._get_timezone_name()
        start = self.pumping_start
        pump = self._get_pump()
        if not start or not pump:
            return '', 0.0, tz_name
        try:
            tz = pytz.timezone(tz_name)
        except Exception:  # pragma: no cover - invalid tz data
            tz = pytz.utc
            tz_name = 'UTC'
        if start.tzinfo:
            local = start.astimezone(tz)
        else:
            local = pytz.utc.localize(start).astimezone(tz)
        candidates = []
        if local.weekday() in _WEEKEND_DAYS:
            candidates.append(('weekend',
                               pump.weekend_surcharge_pct or 0.0))
        night_start = pump.night_start_hour or 0
        night_end = pump.night_end_hour or 0
        if night_start != night_end:
            hour = local.hour
            if night_start < night_end:
                is_night = night_start <= hour < night_end
            else:  # window wraps midnight
                is_night = hour >= night_start or hour < night_end
            if is_night:
                candidates.append(('night',
                                   pump.night_surcharge_pct or 0.0))
        if not candidates:
            return '', 0.0, tz_name
        candidates.sort(
            key=lambda item: (item[1], 1 if item[0] == 'weekend' else 0))
        kind, pct = candidates[-1]
        return kind, pct, tz_name

    def _build_pricing_summary(self):
        """Deterministic one-line-per-component summary (§7.6),
        used live (draft) and frozen at signature."""
        pump = self._get_pump()
        step = pump.billable_rounding_hours if pump else 0.25
        rounded, _billable = self._rounded_hours(
            self.calc_real_hours, step,
            pump.min_billable_hours if pump else 0.0)
        kind, pct, tz_name = self._surcharge_info()
        if kind == 'night':
            surcharge_label = _('nuit')
        elif kind == 'weekend':
            surcharge_label = _('week-end')
        else:
            surcharge_label = _('aucun')
        free_minutes = pump.waiting_free_minutes if pump else 0
        lines = [
            _('Durée réelle de pompage : %(hours).2f h',
              hours=self.calc_real_hours or 0.0),
            _('Arrondi par tranche commencée (pas %(step).2f h) : '
              '%(rounded).2f h',
              step=step or 0.0, rounded=rounded),
            _('Minimum facturable : %(minimum).2f h — appliqué : '
              '%(applied)s',
              minimum=(pump.min_billable_hours if pump else 0.0),
              applied=_('oui') if self.calc_minimum_applied
              else _('non')),
            _('Heures facturées : %(hours).2f h × %(rate).2f €/h '
              '= %(amount).2f €',
              hours=self.calc_billable_hours or 0.0,
              rate=(pump.hourly_rate if pump else 0.0),
              amount=self.calc_billable_amount or 0.0),
            _('Attente totale : %(total).2f h — franchise '
              '%(free)s min — facturée : %(hours).2f h × '
              '%(rate).2f €/h = %(amount).2f €',
              total=self.calc_waiting_total_hours or 0.0,
              free=free_minutes,
              hours=self.calc_waiting_billable_hours or 0.0,
              rate=(pump.waiting_rate_per_hour if pump else 0.0),
              amount=self.calc_waiting_amount or 0.0),
            _('Transport aller-retour : %(km).2f km × %(rate).2f €/km '
              '= %(amount).2f €',
              km=self.transport_distance_km or 0.0,
              rate=(pump.transport_rate_per_km if pump else 0.0),
              amount=self.calc_transport_amount or 0.0),
            _('Nettoyage (%(place)s) : %(amount).2f €',
              place=_('chantier') if self.cleaning_location == 'site'
              else _('dépôt'),
              amount=self.calc_cleaning_amount or 0.0),
            _('Supplément %(kind)s : %(pct).2f %% (fuseau %(tz)s) '
              '= %(amount).2f €',
              kind=surcharge_label, pct=self.calc_surcharge_pct or 0.0,
              tz=tz_name, amount=self.calc_surcharge_amount or 0.0),
            _('Total : %(amount).2f €',
              amount=self.calc_total_amount or 0.0),
        ]
        return '\n'.join(lines)

    # ------------------------------------------------------------------
    # Preview computes
    # ------------------------------------------------------------------
    @api.depends('pumping_start', 'pumping_end')
    def _compute_calc_real_hours(self):
        for ticket in self:
            if ticket.pumping_start and ticket.pumping_end:
                delta = ticket.pumping_end - ticket.pumping_start
                ticket.calc_real_hours = max(
                    0.0, delta.total_seconds() / 3600.0)
            else:
                ticket.calc_real_hours = 0.0

    @api.depends('calc_real_hours',
                 'booking_id.pump_id.min_billable_hours',
                 'booking_id.pump_id.billable_rounding_hours')
    def _compute_calc_billable_hours(self):
        for ticket in self:
            pump = ticket._get_pump()
            minimum = pump.min_billable_hours if pump else 0.0
            step = pump.billable_rounding_hours if pump else 0.25
            _rounded, billable = ticket._rounded_hours(
                ticket.calc_real_hours, step, minimum)
            ticket.calc_billable_hours = billable

    @api.depends('calc_real_hours',
                 'booking_id.pump_id.min_billable_hours',
                 'booking_id.pump_id.billable_rounding_hours')
    def _compute_calc_minimum(self):
        for ticket in self:
            pump = ticket._get_pump()
            minimum = pump.min_billable_hours if pump else 0.0
            step = pump.billable_rounding_hours if pump else 0.25
            rounded, _billable = ticket._rounded_hours(
                ticket.calc_real_hours, step, minimum)
            ticket.calc_minimum_applied = rounded < (minimum or 0.0)

    @api.depends('waiting_line_ids.duration_hours')
    def _compute_calc_waiting_total(self):
        for ticket in self:
            ticket.calc_waiting_total_hours = sum(
                ticket.waiting_line_ids.mapped('duration_hours'))

    @api.depends('calc_waiting_total_hours',
                 'booking_id.pump_id.waiting_free_minutes')
    def _compute_calc_waiting_billable(self):
        for ticket in self:
            pump = ticket._get_pump()
            free_hours = ((pump.waiting_free_minutes if pump else 0)
                          or 0) / 60.0
            ticket.calc_waiting_billable_hours = round(max(
                0.0, (ticket.calc_waiting_total_hours or 0.0)
                - free_hours), 2)

    @api.depends('calc_billable_hours', 'booking_id.pump_id.hourly_rate')
    def _compute_calc_billable_amount(self):
        for ticket in self:
            pump = ticket._get_pump()
            rate = pump.hourly_rate if pump else 0.0
            ticket.calc_billable_amount = round(
                (ticket.calc_billable_hours or 0.0) * (rate or 0.0), 2)

    @api.depends('calc_waiting_billable_hours',
                 'booking_id.pump_id.waiting_rate_per_hour')
    def _compute_calc_waiting_amount(self):
        for ticket in self:
            pump = ticket._get_pump()
            rate = pump.waiting_rate_per_hour if pump else 0.0
            ticket.calc_waiting_amount = round(
                (ticket.calc_waiting_billable_hours or 0.0)
                * (rate or 0.0), 2)

    @api.depends('transport_distance_km',
                 'booking_id.pump_id.transport_rate_per_km')
    def _compute_calc_transport_amount(self):
        for ticket in self:
            pump = ticket._get_pump()
            rate = pump.transport_rate_per_km if pump else 0.0
            ticket.calc_transport_amount = round(
                (ticket.transport_distance_km or 0.0) * (rate or 0.0), 2)

    @api.depends('cleaning_location',
                 'booking_id.pump_id.cleaning_fee_outside_depot')
    def _compute_calc_cleaning_amount(self):
        for ticket in self:
            pump = ticket._get_pump()
            fee = pump.cleaning_fee_outside_depot if pump else 0.0
            ticket.calc_cleaning_amount = round(fee or 0.0, 2) \
                if ticket.cleaning_location == 'site' else 0.0

    @api.depends('pumping_start',
                 'booking_id.pump_id.night_start_hour',
                 'booking_id.pump_id.night_end_hour',
                 'booking_id.pump_id.night_surcharge_pct',
                 'booking_id.pump_id.weekend_surcharge_pct',
                 'company_id', 'booking_id.operator_id',
                 'booking_id.operator_id.tz')
    def _compute_calc_surcharge(self):
        for ticket in self:
            kind, pct, _tz_name = ticket._surcharge_info()
            ticket.calc_surcharge_kind = kind
            ticket.calc_surcharge_pct = pct

    @api.depends('calc_surcharge_kind', 'calc_surcharge_pct',
                 'calc_billable_amount')
    def _compute_calc_surcharge_amount(self):
        for ticket in self:
            # No eligibility → kind '' and pct 0 → amount naturally 0.
            ticket.calc_surcharge_amount = round(
                (ticket.calc_billable_amount or 0.0)
                * (ticket.calc_surcharge_pct or 0.0) / 100.0, 2)

    @api.depends('calc_billable_amount', 'calc_waiting_amount',
                 'calc_transport_amount', 'calc_cleaning_amount',
                 'calc_surcharge_amount')
    def _compute_calc_total(self):
        for ticket in self:
            ticket.calc_total_amount = round(
                (ticket.calc_billable_amount or 0.0)
                + (ticket.calc_waiting_amount or 0.0)
                + (ticket.calc_transport_amount or 0.0)
                + (ticket.calc_cleaning_amount or 0.0)
                + (ticket.calc_surcharge_amount or 0.0), 2)

    # ------------------------------------------------------------------
    # Final computes: signed snapshot when signed, live calc otherwise
    # ------------------------------------------------------------------
    def _final_value(self, signed_value, calc_value):
        return signed_value if self.state == 'signed' else calc_value

    @api.depends('state', 'signed_billable_hours', 'calc_billable_hours')
    def _compute_final_billable_hours(self):
        for ticket in self:
            ticket.final_billable_hours = ticket._final_value(
                ticket.signed_billable_hours, ticket.calc_billable_hours)

    @api.depends('state', 'signed_waiting_billable_hours',
                 'calc_waiting_billable_hours')
    def _compute_final_waiting_hours(self):
        for ticket in self:
            ticket.final_waiting_billable_hours = ticket._final_value(
                ticket.signed_waiting_billable_hours,
                ticket.calc_waiting_billable_hours)

    @api.depends('state', 'signed_billable_amount',
                 'calc_billable_amount')
    def _compute_final_billable_amount(self):
        for ticket in self:
            ticket.final_billable_amount = ticket._final_value(
                ticket.signed_billable_amount,
                ticket.calc_billable_amount)

    @api.depends('state', 'signed_waiting_amount', 'calc_waiting_amount')
    def _compute_final_waiting_amount(self):
        for ticket in self:
            ticket.final_waiting_amount = ticket._final_value(
                ticket.signed_waiting_amount, ticket.calc_waiting_amount)

    @api.depends('state', 'signed_transport_amount',
                 'calc_transport_amount')
    def _compute_final_transport_amount(self):
        for ticket in self:
            ticket.final_transport_amount = ticket._final_value(
                ticket.signed_transport_amount,
                ticket.calc_transport_amount)

    @api.depends('state', 'signed_cleaning_amount',
                 'calc_cleaning_amount')
    def _compute_final_cleaning_amount(self):
        for ticket in self:
            ticket.final_cleaning_amount = ticket._final_value(
                ticket.signed_cleaning_amount,
                ticket.calc_cleaning_amount)

    @api.depends('state', 'signed_surcharge_amount',
                 'calc_surcharge_amount')
    def _compute_final_surcharge_amount(self):
        for ticket in self:
            ticket.final_surcharge_amount = ticket._final_value(
                ticket.signed_surcharge_amount,
                ticket.calc_surcharge_amount)

    @api.depends('state', 'signed_surcharge_kind', 'calc_surcharge_kind')
    def _compute_final_surcharge_kind(self):
        for ticket in self:
            ticket.final_surcharge_kind = ticket._final_value(
                ticket.signed_surcharge_kind or '',
                ticket.calc_surcharge_kind or '')

    @api.depends('state', 'signed_surcharge_pct', 'calc_surcharge_pct')
    def _compute_final_surcharge_pct(self):
        for ticket in self:
            ticket.final_surcharge_pct = ticket._final_value(
                ticket.signed_surcharge_pct, ticket.calc_surcharge_pct)

    @api.depends('state', 'signed_total_amount', 'calc_total_amount')
    def _compute_final_total_amount(self):
        for ticket in self:
            ticket.final_total_amount = ticket._final_value(
                ticket.signed_total_amount, ticket.calc_total_amount)

    @api.depends(
        'state', 'signed_pricing_summary',
        'calc_real_hours', 'calc_billable_hours',
        'calc_minimum_applied', 'calc_waiting_total_hours',
        'calc_waiting_billable_hours', 'calc_billable_amount',
        'calc_waiting_amount', 'calc_transport_amount',
        'calc_cleaning_amount', 'calc_surcharge_kind',
        'calc_surcharge_pct', 'calc_surcharge_amount',
        'calc_total_amount', 'pumping_start', 'pumping_end',
        'transport_distance_km', 'cleaning_location',
        'booking_id.pump_id.hourly_rate',
        'booking_id.pump_id.min_billable_hours',
        'booking_id.pump_id.billable_rounding_hours',
        'booking_id.pump_id.waiting_rate_per_hour',
        'booking_id.pump_id.waiting_free_minutes',
        'booking_id.pump_id.transport_rate_per_km',
        'booking_id.pump_id.cleaning_fee_outside_depot',
        'booking_id.pump_id.night_surcharge_pct',
        'booking_id.pump_id.weekend_surcharge_pct',
        'booking_id.pump_id.night_start_hour',
        'booking_id.pump_id.night_end_hour',
        'company_id', 'booking_id.operator_id',
        'booking_id.operator_id.tz')
    def _compute_final_summary(self):
        for ticket in self:
            if ticket.state == 'signed':
                ticket.final_pricing_summary = \
                    ticket.signed_pricing_summary or ''
            else:
                ticket.final_pricing_summary = \
                    ticket._build_pricing_summary()

    # ------------------------------------------------------------------
    # Signature (§5.3): freeze the snapshot, then derived effects
    # ------------------------------------------------------------------
    def action_sign(self):
        now = fields.Datetime.now()
        for ticket in self:
            if ticket.state != 'draft':
                raise ValidationError(_(
                    'Ticket %(name)s déjà signé : la signature est '
                    'irréversible.', name=ticket.name))
            booking = ticket.booking_id
            if not booking or booking.state != 'confirmed' \
                    or not booking.pump_id or not booking.operator_id:
                raise ValidationError(_(
                    'Signature impossible : le booking du ticket '
                    '%(name)s doit être confirmé avec pompe et '
                    'opérateur affectés.',
                    name=ticket.name))
            for label, value in (
                    ('arrivée', ticket.arrival_time),
                    ('début de pompage', ticket.pumping_start),
                    ('fin de pompage', ticket.pumping_end),
                    ('retour dépôt', ticket.return_depot_time)):
                if not value:
                    raise ValidationError(_(
                        'Signature impossible : « %(label)s » manquant '
                        'sur le ticket %(name)s.',
                        label=label, name=ticket.name))
            if not (ticket.arrival_time <= ticket.pumping_start
                    <= ticket.pumping_end <= ticket.return_depot_time):
                raise ValidationError(_(
                    'Signature impossible : timeline non chronologique.'))
            if ticket.pumping_end <= ticket.pumping_start:
                raise ValidationError(_(
                    'Signature impossible : fin de pompage égale ou '
                    'antérieure au début de pompage.'))
            if not (ticket.operator_signature_name or '').strip() \
                    or not (ticket.site_signature_name or '').strip():
                raise ValidationError(_(
                    'Signature impossible : les noms des deux '
                    'signataires (opérateur et chantier) sont requis.'))
            if (ticket.pumped_volume_m3 or 0) < 0:
                raise ValidationError(_(
                    'Signature impossible : volume pompé négatif.'))
            # Unset floats read back 0.0 — see _check_engine_pair.
            start_set = bool(ticket.engine_hours_start)
            end_set = bool(ticket.engine_hours_end)
            if start_set != end_set:
                raise ValidationError(_(
                    'Signature impossible : compteurs moteur début '
                    'et fin à renseigner ensemble.'))
            if start_set and ticket.engine_hours_end \
                    < ticket.engine_hours_start:
                raise ValidationError(_(
                    'Signature impossible : compteur moteur fin '
                    '< début.'))
            ticket._validate_waiting_segments()

            summary = ticket._build_pricing_summary()
            ticket.write({
                'signed_billable_hours': ticket.calc_billable_hours,
                'signed_waiting_billable_hours':
                    ticket.calc_waiting_billable_hours,
                'signed_billable_amount': ticket.calc_billable_amount,
                'signed_waiting_amount': ticket.calc_waiting_amount,
                'signed_transport_amount': ticket.calc_transport_amount,
                'signed_cleaning_amount': ticket.calc_cleaning_amount,
                'signed_surcharge_amount': ticket.calc_surcharge_amount,
                'signed_total_amount': ticket.calc_total_amount,
                'signed_surcharge_kind': ticket.calc_surcharge_kind or '',
                'signed_surcharge_pct': ticket.calc_surcharge_pct or 0.0,
                'signed_pricing_summary': summary,
                'operator_signature_at':
                    ticket.operator_signature_at or now,
                'site_signature_at': ticket.site_signature_at or now,
                'signed_at': now,
                'signed_by_id': self.env.user.id,
                'state': 'signed',
            })
            # Derived effects.  sudo() is justified here: the
            # operator signing a field ticket has no write right on
            # concrete.pump / concrete.booking (access matrix §6.2),
            # and these writes touch only fields derived from the
            # just-signed ticket.  Access to the signature itself was
            # re-checked by the gates above.
            pump = booking.pump_id
            if start_set and end_set:
                pump.sudo().write({
                    'current_engine_hours': ticket.engine_hours_end})
            if pump.status == 'on_job':
                pump.sudo().write({'status': 'available'})
            booking.sudo().write({'state': 'completed'})
        return True

    # ------------------------------------------------------------------
    # Invoicing (§8): one draft, idempotent, never posted
    # ------------------------------------------------------------------
    def _resolve_income_account(self):
        """product → category → first income account of the company.
        Resolved *before* any move creation so a missing chart of
        accounts never leaves an orphan invoice."""
        pump = self._get_pump()
        product = pump.service_product_id if pump else False
        company = self.company_id
        if product:
            product_company = product.with_company(company)
            account = product_company.property_account_income_id
            if account:
                return account
            category = product_company.product_tmpl_id.categ_id
            if category:
                category_company = category.with_company(company)
                account = getattr(
                    category_company,
                    'property_account_income_categ_id', False) \
                    or getattr(category_company,
                               'property_account_income_id', False)
                if account:
                    return account
        account = self.env['account.account'].search([
            ('company_ids', '=', company.id),
            ('account_type', '=', 'income'),
        ], order='code asc, id asc', limit=1)
        if not account:
            raise ValidationError(_(
                'Aucun compte de revenu résoluble pour la société '
                '%(company)s : configurez le produit service de la '
                'pompe ou un compte de produits/revenus.',
                company=company.name))
        return account

    @staticmethod
    def _invoice_line(qty, amount, name, product_id, account_id):
        return {
            'product_id': product_id or False,
            'name': name,
            'quantity': qty,
            'price_unit': amount / qty if qty else amount,
            'account_id': account_id,
            'tax_ids': [fields.Command.clear()],
        }

    def action_create_invoice(self):
        created_moves = self.env['account.move']
        for ticket in self:
            if ticket.state != 'signed':
                raise ValidationError(_(
                    'Facture impossible : le ticket %(name)s n\'est '
                    'pas signé.', name=ticket.name))
            if (ticket.signed_total_amount or 0) <= 0:
                raise ValidationError(_(
                    'Facture impossible : total signé nul pour le '
                    'ticket %(name)s — configurez les tarifs de la '
                    'pompe.', name=ticket.name))
            # (a) Already linked: reopen, create nothing.
            if ticket.invoice_id:
                created_moves |= ticket.invoice_id
                continue
            # (b) Adopt an orphan draft referenced by the ticket name.
            adopted = self.env['account.move'].search([
                ('move_type', '=', 'out_invoice'),
                ('company_id', '=', ticket.company_id.id),
                ('ref', '=', ticket.name),
            ], order='id asc', limit=1)
            if adopted:
                ticket.write({'invoice_id': adopted.id})
                created_moves |= adopted
                continue
            # (c) Create.  Account resolved before creation.
            account = ticket._resolve_income_account()
            pump = ticket._get_pump()
            product_id = pump.service_product_id.id if pump \
                and pump.service_product_id else False
            lines = []
            if ticket.signed_billable_hours > 0 \
                    and ticket.signed_billable_amount > 0:
                lines.append(ticket._invoice_line(
                    ticket.signed_billable_hours,
                    ticket.signed_billable_amount,
                    _(u'Pompage — %(hours)s h facturées',
                      hours='%g' % ticket.signed_billable_hours),
                    product_id, account.id))
            if ticket.signed_waiting_billable_hours > 0 \
                    and ticket.signed_waiting_amount > 0:
                lines.append(ticket._invoice_line(
                    ticket.signed_waiting_billable_hours,
                    ticket.signed_waiting_amount,
                    _('Attente chantier facturable'),
                    product_id, account.id))
            if ticket.transport_distance_km > 0 \
                    and ticket.signed_transport_amount > 0:
                lines.append(ticket._invoice_line(
                    ticket.transport_distance_km,
                    ticket.signed_transport_amount,
                    _('Transport aller-retour'),
                    product_id, account.id))
            if ticket.signed_cleaning_amount > 0:
                lines.append(ticket._invoice_line(
                    1, ticket.signed_cleaning_amount,
                    _('Nettoyage hors dépôt'),
                    product_id, account.id))
            if ticket.signed_surcharge_amount > 0:
                pct_text = '%g' % (ticket.final_surcharge_pct or 0.0)
                if ticket.final_surcharge_kind == 'weekend':
                    label = _('Supplément week-end (%(pct)s %%)',
                              pct=pct_text)
                elif ticket.final_surcharge_kind == 'night':
                    label = _('Supplément nuit (%(pct)s %%)',
                              pct=pct_text)
                else:
                    label = _('Supplément')
                lines.append(ticket._invoice_line(
                    1, ticket.signed_surcharge_amount, label,
                    product_id, account.id))
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': ticket.partner_id.id,
                'company_id': ticket.company_id.id,
                'invoice_date': fields.Date.today(),
                'ref': ticket.name,
                'invoice_line_ids': [
                    fields.Command.create(vals) for vals in lines],
            })
            ticket.write({'invoice_id': move.id})
            created_moves |= move
        if len(created_moves) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Facture brouillon'),
                'res_model': 'account.move',
                'res_id': created_moves.id,
                'view_mode': 'form',
                'views': [(False, 'form')],
                'target': 'current',
            }
        return True

    # ------------------------------------------------------------------
    # Cron 1 — unsigned tickets from J+1 (§9.1)
    # ------------------------------------------------------------------
    @api.model
    def cron_create_unsigned_tickets(self):
        today = fields.Date.today()
        from datetime import datetime, time
        day_start = datetime.combine(today, time.min)
        # state=draft AND (pumping_start < today
        #                  OR (no pumping_start AND arrival < today))
        candidates = self.search([
            '&', ('state', '=', 'draft'),
            '|',
            '&', ('pumping_start', '!=', False),
            ('pumping_start', '<', day_start),
            '&', ('pumping_start', '=', False),
            '&', ('arrival_time', '!=', False),
            ('arrival_time', '<', day_start),
        ])
        admin = self.env.ref('base.user_admin',
                             raise_if_not_found=False)
        for ticket in candidates:
            operator = ticket.operator_id
            if operator and operator.active:
                assignee_id = operator.id
            elif admin:
                assignee_id = admin.id
            else:  # pragma: no cover - admin always exists in base
                assignee_id = self.env.user.id
            note = _(
                '<p>Ticket %(ticket)s non signé — client %(partner)s, '
                'chantier %(site)s, pompe %(pump)s.</p>',
                ticket=ticket.name,
                partner=ticket.partner_id.name or '?',
                site=ticket.site_name or '?',
                pump=ticket.pump_id.name or '?')
            schedule_activity(
                self.env, 'concrete.intervention', ticket.id,
                _('Ticket d\'intervention non signé'), note,
                assignee_id, today)
        return True

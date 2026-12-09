# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .concrete_utils import ref_id, schedule_activity


_PUMP_RANGES = (
    # (field, minimum, maximum, label)
    ('max_reach_m', 0.0, None, 'portée max'),
    ('nominal_flow_m3h', 0.0, None, 'débit nominal'),
    ('current_engine_hours', 0.0, None, 'compteur moteur courant'),
    ('maintenance_threshold_hours', 0.0, None, 'seuil de révision'),
    ('hourly_rate', 0.0, None, 'tarif horaire'),
    ('min_billable_hours', 0.0, None, 'minimum facturable'),
    ('waiting_rate_per_hour', 0.0, None, 'tarif attente'),
    ('waiting_free_minutes', 0, None, 'franchise d\'attente'),
    ('transport_rate_per_km', 0.0, None, 'tarif transport au km'),
    ('cleaning_fee_outside_depot', 0.0, None, 'forfait nettoyage'),
    ('night_surcharge_pct', 0.0, 100.0, 'pourcentage nuit'),
    ('weekend_surcharge_pct', 0.0, 100.0, 'pourcentage week-end'),
    ('night_start_hour', 0, 23, 'heure de début de nuit'),
    ('night_end_hour', 0, 23, 'heure de fin de nuit'),
)


class ConcretePump(models.Model):
    _name = 'concrete.pump'
    _description = 'Pompe à béton'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name, id'
    _check_company_auto = True

    name = fields.Char(string='Nom interne', required=True)
    type = fields.Selection(
        [('boom', 'Boom'), ('line', 'Line (tuyauterie)'),
         ('stationary', 'Stationary')],
        string='Type', required=True, default='boom')
    depot_id = fields.Many2one(
        'res.partner', string='Dépôt', ondelete='set null',
        check_company=False, domain="[('is_company', '=', True)]",
        help='Dépôt de rattachement (partenaire société, pas un '
             'entrepôt stock : le module ne consomme aucun stock).')
    max_reach_m = fields.Float(
        string='Portée max (m)', default=0.0, digits=(16, 2),
        help='Portée catalogue saisie, jamais calculée.')
    nominal_flow_m3h = fields.Float(
        string='Débit nominal (m³/h)', default=0.0, digits=(16, 2))
    vehicle_registration = fields.Char(
        string='Immatriculation du porteur',
        help='Texte libre : aucun lien fleet en V1.')
    status = fields.Selection(
        [('available', 'Disponible'), ('workshop', 'Atelier'),
         ('on_job', 'En mission')],
        string='Statut', required=True, default='available',
        tracking=True,
        help='Workflow stocké piloté par boutons et effets de '
             'ticket (§5.2), pas un calcul temporel.')
    current_engine_hours = fields.Float(
        string='Compteur moteur courant (h)', required=True,
        default=0.0, digits=(16, 2),
        help='Alimenté à la signature d\'un ticket ; correction '
             'manuelle réservée au groupe manager (vue).')
    maintenance_threshold_hours = fields.Float(
        string='Seuil de révision (h compteur)', required=True,
        default=0.0, digits=(16, 2),
        help='0 = alerte de révision désactivée.')
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')

    # Tarifs par pompe uniquement en V1 (aucun repli global société).
    hourly_rate = fields.Float(
        string='Tarif horaire (€)', required=True, default=0.0,
        digits=(16, 2), help='€/h pompe + opérateur.')
    min_billable_hours = fields.Float(
        string='Minimum facturable (h)', required=True, default=0.0,
        digits=(16, 2), help='0 = aucun minimum.')
    billable_rounding_hours = fields.Float(
        string='Pas d\'arrondi facturable (h)', required=True,
        default=0.25, digits=(16, 2),
        help='Arrondi par tranche commencée (plafond), 0 < pas ≤ 1.')
    waiting_rate_per_hour = fields.Float(
        string='Tarif attente (€/h)', required=True, default=0.0,
        digits=(16, 2))
    waiting_free_minutes = fields.Integer(
        string='Franchise d\'attente (min)', required=True, default=0)
    transport_rate_per_km = fields.Float(
        string='Tarif transport (€/km)', required=True, default=0.0,
        digits=(16, 2), help='€/km aller-retour, distance saisie.')
    cleaning_fee_outside_depot = fields.Float(
        string='Nettoyage hors dépôt (€)', required=True, default=0.0,
        digits=(16, 2))
    night_surcharge_pct = fields.Float(
        string='Supplément nuit (%)', required=True, default=0.0,
        digits=(16, 2))
    weekend_surcharge_pct = fields.Float(
        string='Supplément week-end (%)', required=True, default=0.0,
        digits=(16, 2))
    night_start_hour = fields.Integer(
        string='Début de nuit (heure locale)', required=True,
        default=22,
        help='Borne locale société. start == end : pas de nuit.')
    night_end_hour = fields.Integer(
        string='Fin de nuit (heure locale)', required=True, default=6)
    service_product_id = fields.Many2one(
        'product.product', string='Produit service facturé',
        ondelete='restrict', check_company=False,
        domain="[('type', '=', 'service')]",
        help='Produit des lignes de facture (service générique).')

    _sql_constraints = [
        ('pump_name_company_unique', 'UNIQUE(company_id, name)',
         'Une autre pompe porte déjà ce nom dans cette société.'),
        ('pump_positive_values',
         'CHECK('
         'max_reach_m >= 0 AND nominal_flow_m3h >= 0 '
         'AND current_engine_hours >= 0 '
         'AND maintenance_threshold_hours >= 0 '
         'AND hourly_rate >= 0 AND min_billable_hours >= 0 '
         'AND waiting_rate_per_hour >= 0 AND waiting_free_minutes >= 0 '
         'AND transport_rate_per_km >= 0 '
         'AND cleaning_fee_outside_depot >= 0 '
         'AND billable_rounding_hours > 0 '
         'AND billable_rounding_hours <= 1 '
         'AND night_surcharge_pct >= 0 AND night_surcharge_pct <= 100 '
         'AND weekend_surcharge_pct >= 0 '
         'AND weekend_surcharge_pct <= 100 '
         'AND night_start_hour >= 0 AND night_start_hour <= 23 '
         'AND night_end_hour >= 0 AND night_end_hour <= 23)',
         'Valeurs de pompe/tarifs hors limites autorisées.'),
    ]

    # ------------------------------------------------------------------
    # Pre-create / pre-write guards.  SQL UNIQUE fires at INSERT,
    # before @api.constrains, so duplicate names are rejected here
    # with a clean ValidationError (batch and database).
    # ------------------------------------------------------------------
    def _check_duplicate_name(self, name, company_id, exclude_ids=()):
        # sudo(): existence check only, on caller-supplied values;
        # record rules must not hide a same-name pump of a company
        # the caller cannot see and then surface a raw SQL error.
        domain = [('company_id', '=', company_id), ('name', '=', name)]
        if exclude_ids:
            domain.append(('id', 'not in', tuple(exclude_ids)))
        if self.sudo().search(domain, limit=1):
            raise ValidationError(_(
                'Une pompe nommée « %(name)s » existe déjà dans '
                'cette société.', name=name))

    @api.model_create_multi
    def create(self, vals_list):
        seen = set()
        for vals in vals_list:
            company_id = ref_id(vals.get('company_id')) \
                or self.env.company.id
            name = vals.get('name')
            if not name:
                continue  # required field error surfaces by ORM
            key = (company_id, name)
            if key in seen:
                raise ValidationError(_(
                    'Nom de pompe « %(name)s » en double dans le lot '
                    'pour cette société.', name=name))
            seen.add(key)
            self._check_duplicate_name(name, company_id)
        return super().create(vals_list)

    def write(self, vals):
        if 'name' in vals or 'company_id' in vals:
            for pump in self:
                name = vals.get('name', pump.name)
                company_id = ref_id(vals.get('company_id')) \
                    or pump.company_id.id or self.env.company.id
                if name:
                    self._check_duplicate_name(
                        name, company_id, exclude_ids=(pump.id,))
        return super().write(vals)

    def unlink(self):
        # (1) Access rights first, business guards second (§4.5).
        check_access = getattr(self, 'check_access', None)
        if check_access:
            check_access('unlink')
        else:  # pragma: no cover - older versions fallback
            self.check_access_rights('unlink')
            self.check_access_rule('unlink')
        for pump in self:
            # sudo(): existence only — the history-preservation
            # guard must also see bookings hidden by record rules.
            if self.env['concrete.booking'].sudo().search([
                    ('pump_id', '=', pump.id)], limit=1):
                raise ValidationError(_(
                    'La pompe « %(name)s » est référencée par des '
                    'bookings : suppression refusée (historique).',
                    name=pump.name))
            if self.env['concrete.intervention'].sudo().search([
                    ('booking_id.pump_id', '=', pump.id)], limit=1):
                raise ValidationError(_(
                    'La pompe « %(name)s » est référencée par des '
                    'tickets d\'intervention : suppression refusée.',
                    name=pump.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Constraints (double layer of the SQL CHECKs)
    # ------------------------------------------------------------------
    @api.constrains(
        'max_reach_m', 'nominal_flow_m3h', 'current_engine_hours',
        'maintenance_threshold_hours', 'hourly_rate',
        'min_billable_hours', 'waiting_rate_per_hour',
        'waiting_free_minutes', 'transport_rate_per_km',
        'cleaning_fee_outside_depot', 'night_surcharge_pct',
        'weekend_surcharge_pct', 'night_start_hour', 'night_end_hour')
    def _check_pump_ranges(self):
        for pump in self:
            for field_name, minimum, maximum, label in _PUMP_RANGES:
                value = pump[field_name] or 0
                if value < minimum or (maximum is not None
                                        and value > maximum):
                    raise ValidationError(_(
                        'Le champ « %(label)s » doit être compris '
                        'entre %(min)s et %(max)s.',
                        label=label, min=minimum,
                        max=maximum if maximum is not None else '∞'))

    @api.constrains('billable_rounding_hours')
    def _check_rounding_step(self):
        for pump in self:
            step = pump.billable_rounding_hours or 0
            if not (0 < step <= 1):
                raise ValidationError(_(
                    'Le pas d\'arrondi facturable doit être '
                    'strictement positif et ≤ 1 h.'))

    # ------------------------------------------------------------------
    # Workflow buttons (§5.2)
    # ------------------------------------------------------------------
    def _draft_interventions(self):
        return self.env['concrete.intervention'].search([
            ('pump_id', 'in', self.ids), ('state', '=', 'draft')])

    def action_set_workshop(self):
        self.write({'status': 'workshop'})
        return True

    def action_set_available(self):
        drafts = self._draft_interventions()
        if drafts:
            raise ValidationError(_(
                'Pompe non libérable : le(s) ticket(s) brouillon '
                '%(names)s sont encore ouverts.',
                names=', '.join(drafts.mapped('name'))))
        self.write({'status': 'available'})
        return True

    # ------------------------------------------------------------------
    # Cron 2 — maintenance threshold activity (§9.2)
    # ------------------------------------------------------------------
    @api.model
    def cron_create_maintenance_alerts(self):
        today = fields.Date.today()
        admin = self.env.ref('base.user_admin',
                             raise_if_not_found=False)
        candidates = self.search([
            ('maintenance_threshold_hours', '>', 0)])
        for pump in candidates:
            # Two-field comparison cannot be expressed in a domain.
            if pump.current_engine_hours \
                    < pump.maintenance_threshold_hours:
                continue
            note = _(
                '<p>La pompe %(name)s a atteint %(hours)s h compteur '
                '(seuil de révision : %(threshold)s h). Prévoir la '
                'révision.</p>',
                name=pump.name,
                hours=pump.current_engine_hours,
                threshold=pump.maintenance_threshold_hours)
            schedule_activity(
                self.env, 'concrete.pump', pump.id,
                _('Révision pompe à prévoir'), note,
                admin.id if admin else self.env.user.id, today)
        return True

    # ------------------------------------------------------------------
    # Dashboard data (§9.3) — exact JSON keys, pre-rounded in Python
    # ------------------------------------------------------------------
    @api.model
    def get_dashboard_data(self):
        today = fields.Date.today()
        now = fields.Datetime.now()
        day_start = datetime.combine(today, time.min)
        day_end = day_start + timedelta(days=1)
        period_start_date = today - timedelta(days=6)
        period_start = datetime.combine(period_start_date, time.min)
        company = self.env.company

        def _booking_item(booking):
            return {
                'booking_id': booking.id,
                'start': booking.scheduled_start.isoformat()
                if booking.scheduled_start else False,
                'end': booking.scheduled_end.isoformat()
                if booking.scheduled_end else False,
                'operator_name': booking.operator_id.name or '',
                'site_name': booking.site_name or '',
                'partner_name': booking.partner_id.name or '',
                'state': booking.state,
            }

        def _signed_metrics(pump, window_start, window_end):
            signed = self.env['concrete.intervention'].search([
                ('pump_id', '=', pump.id),
                ('state', '=', 'signed'),
                ('pumping_start', '>=', window_start),
                ('pumping_start', '<', window_end),
            ])
            return {
                'billable': round(
                    sum(signed.mapped('signed_billable_hours')), 2),
                'pumped': round(
                    sum(signed.mapped('pumped_volume_m3')), 2),
                'waiting_hours': round(
                    sum(signed.mapped(
                        'signed_waiting_billable_hours')), 2),
                'waiting_amount': round(
                    sum(signed.mapped('signed_waiting_amount')), 2),
                'count': len(signed),
            }

        pumps_data = []
        totals = {'billable_hours': 0.0, 'pumped_m3': 0.0,
                  'waiting_billable_hours': 0.0,
                  'waiting_amount': 0.0, 'signed_count': 0}
        pumps = self.search([('company_id', '=', company.id)],
                            order='name asc, id asc')
        for pump in pumps:
            current = self.env['concrete.booking'].search([
                ('pump_id', '=', pump.id),
                ('state', '=', 'confirmed'),
                ('scheduled_start', '<=', now),
                ('scheduled_end', '>', now),
            ], order='scheduled_start desc, id desc', limit=1)
            if current:
                current_id = current.id
                operator_id = current.operator_id.id or False
                operator_name = current.operator_id.name or ''
                site_name = current.site_name or ''
                partner_name = current.partner_id.name or ''
                remaining = round(
                    (current.scheduled_end - now).total_seconds()
                    / 3600.0, 2) if current.scheduled_end else 0.0
            else:
                current_id = False
                operator_id = False
                operator_name = ''
                site_name = ''
                partner_name = ''
                remaining = 0.0
            today_bookings = self.env['concrete.booking'].search([
                ('pump_id', '=', pump.id),
                ('state', 'in', ('confirmed', 'completed')),
                ('scheduled_start', '<', day_end),
                ('scheduled_end', '>', day_start),
            ], order='scheduled_start asc, id asc')
            week_bookings = self.env['concrete.booking'].search([
                ('pump_id', '=', pump.id),
                ('state', 'in', ('confirmed', 'completed')),
                ('scheduled_start', '<', day_end),
                ('scheduled_end', '>', period_start),
            ], order='scheduled_start asc, id asc')
            day_metrics = _signed_metrics(pump, day_start, day_end)
            period_metrics = _signed_metrics(
                pump, period_start, day_end)
            pumps_data.append({
                'pump_id': pump.id,
                'pump_name': pump.name,
                'status': pump.status,
                'current_booking_id': current_id,
                'operator_id': operator_id,
                'operator_name': operator_name,
                'site_name': site_name,
                'partner_name': partner_name,
                'remaining_hours': remaining,
                'today_bookings': [
                    _booking_item(b) for b in today_bookings],
                'week_bookings': [
                    _booking_item(b) for b in week_bookings],
                'today_billable_hours': day_metrics['billable'],
                'today_pumped_m3': day_metrics['pumped'],
                'today_waiting_billable_hours':
                    day_metrics['waiting_hours'],
                'period_billable_hours':
                    period_metrics['billable'],
                'utilization_pct': round(
                    100.0 * period_metrics['billable'] / 168.0, 1),
                'engine_hours': pump.current_engine_hours or 0.0,
            })
            totals['billable_hours'] = round(
                totals['billable_hours'] + day_metrics['billable'], 2)
            totals['pumped_m3'] = round(
                totals['pumped_m3'] + day_metrics['pumped'], 2)
            totals['waiting_billable_hours'] = round(
                totals['waiting_billable_hours']
                + day_metrics['waiting_hours'], 2)
            totals['waiting_amount'] = round(
                totals['waiting_amount']
                + day_metrics['waiting_amount'], 2)
            totals['signed_count'] += day_metrics['count']

        unsigned = self.env['concrete.intervention'].search([
            ('company_id', '=', company.id), ('state', '=', 'draft'),
        ], order='pumping_start asc, name asc, id asc')
        unsigned_data = []
        for ticket in unsigned:
            terrain = ticket.pumping_start or ticket.arrival_time
            unsigned_data.append({
                'intervention_id': ticket.id,
                'name': ticket.name,
                'booking_id': ticket.booking_id.id or False,
                'pump_name': ticket.pump_id.name or '',
                'operator_name': ticket.operator_id.name or '',
                'pumping_start': ticket.pumping_start.isoformat()
                if ticket.pumping_start else False,
                'is_overdue': bool(
                    terrain and terrain.date() < today),
            })

        return {
            'date': today.isoformat(),
            'period_start': period_start_date.isoformat(),
            'period_end': today.isoformat(),
            'pumps': pumps_data,
            'unsigned_tickets': unsigned_data,
            'unsigned_count': len(unsigned_data),
            'today_totals': totals,
        }

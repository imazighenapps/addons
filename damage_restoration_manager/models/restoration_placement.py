# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


def _is_restoration_manager(env):
    if env.su:
        return True
    try:
        return env.user.has_group(
            'damage_restoration_manager.group_restoration_manager')
    except Exception:  # pragma: no cover - group not loaded yet
        return False


def _flag_search_wanted(operator, value):
    """Resolve a boolean-flag search leaf to True/False/'all'/'none'.

    Odoo 18 calls search methods with ('=', True); Odoo 19+
    normalizes boolean equality to ('in', [True]) beforehand.
    """
    if operator == '=':
        return bool(value)
    if operator == '!=':
        return not bool(value)
    if operator in ('in', 'not in'):
        try:
            values = list(value)
        except TypeError:
            return None
        has_true = any(bool(v) for v in values)
        has_false = any(not bool(v) for v in values)
        if operator == 'in':
            if has_true and has_false:
                return 'all'
            if has_true:
                return True
            if has_false:
                return False
            return 'none'
        if has_true and has_false:
            return 'none'
        if has_true:
            return False
        if has_false:
            return True
        return 'all'
    return None


class RestorationPlacement(models.Model):
    _name = 'restoration.placement'
    _description = 'Placement de matériel sur un chantier'
    _order = 'installed_date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True

    name = fields.Char(
        string='Libellé', compute='_compute_name', store=True, readonly=True)
    job_id = fields.Many2one(
        'restoration.job', string='Dossier', required=True, index=True,
        ondelete='cascade', check_company=True)
    equipment_id = fields.Many2one(
        'restoration.equipment', string='Équipement', required=True, index=True,
        ondelete='restrict', check_company=True)
    # Related stored company: deliberately NOT required=True (a NOT NULL
    # related field breaks nested inserts from the parent form).
    company_id = fields.Many2one(
        'res.company', string='Société', related='job_id.company_id',
        store=True, readonly=True, index=True)
    state = fields.Selection(
        [('active', 'En place'), ('retrieved', 'Récupéré')],
        string='État', required=True, default='active', index=True,
        readonly=True, tracking=True)
    installed_date = fields.Datetime(
        string='Date de pose', required=True, default=fields.Datetime.now,
        index=True)
    pickup_date = fields.Datetime(
        string='Date de reprise', index=True, readonly=True, tracking=True)
    installed_by_id = fields.Many2one(
        'res.users', string='Posé par', required=True, index=True,
        default=lambda self: self.env.user)
    retrieved_by_id = fields.Many2one(
        'res.users', string='Repris par', readonly=True, index=True)
    reading_interval_hours = fields.Integer(
        string='Intervalle de relevé (h)', required=True, default=48)
    last_reading_date = fields.Datetime(
        string='Dernier relevé le', compute='_compute_last_reading',
        store=True, readonly=True)
    last_reading_value = fields.Float(
        string='Dernière humidité (%)', compute='_compute_last_reading',
        store=True, readonly=True)
    reading_count = fields.Integer(
        string='Nombre de relevés', compute='_compute_last_reading',
        store=True, readonly=True)
    next_reading_due = fields.Datetime(
        string='Prochain relevé dû', compute='_compute_next_reading_due',
        store=True, readonly=True)
    reading_overdue = fields.Boolean(
        string='Relevé en retard', compute='_compute_reading_overdue',
        search='_search_reading_overdue')
    duration_hours = fields.Float(
        string='Durée (h)', compute='_compute_duration_hours',
        store=True, readonly=True)
    duration_hours_current = fields.Float(
        string='Durée en cours (h)', compute='_compute_duration_hours_current',
        readonly=True,
        help='Affichage temps réel uniquement ; jamais utilisé en recherche.')
    notes = fields.Text(string='Notes')
    reading_ids = fields.One2many(
        'restoration.reading', 'placement_id', string='Relevés')

    _sql_constraints = [
        ('restoration_placement_pickup_dates',
         'CHECK(pickup_date IS NULL OR pickup_date >= installed_date)',
         'La date de reprise ne peut pas précéder la date de pose.'),
        ('restoration_placement_interval_range',
         'CHECK(reading_interval_hours >= 1 AND reading_interval_hours <= 720)',
         'L\'intervalle de relevé doit être compris entre 1 et 720 heures.'),
    ]

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('equipment_id.name', 'job_id.name')
    def _compute_name(self):
        for placement in self:
            equipment_name = placement.equipment_id.name or _('Équipement')
            job_name = placement.job_id.name or ''
            placement.name = '%s — %s' % (equipment_name, job_name) if job_name \
                else equipment_name

    @api.depends('reading_ids.date', 'reading_ids.humidity')
    def _compute_last_reading(self):
        for placement in self:
            readings = placement.reading_ids
            if not readings:
                placement.last_reading_date = False
                placement.last_reading_value = 0.0
                placement.reading_count = 0
                continue
            # Latest reading = max (date, id); insertion order is not enough.
            latest = max(readings, key=lambda reading: (reading.date, reading.id))
            placement.last_reading_date = latest.date
            placement.last_reading_value = latest.humidity or 0.0
            placement.reading_count = len(readings)

    @api.depends('last_reading_date', 'installed_date', 'reading_interval_hours')
    def _compute_next_reading_due(self):
        for placement in self:
            reference = placement.last_reading_date or placement.installed_date
            if reference:
                placement.next_reading_due = reference + timedelta(
                    hours=placement.reading_interval_hours or 48)
            else:
                placement.next_reading_due = False

    @api.depends('installed_date', 'pickup_date')
    def _compute_duration_hours(self):
        for placement in self:
            if placement.pickup_date and placement.installed_date:
                placement.duration_hours = max(
                    0.0,
                    (placement.pickup_date - placement.installed_date).total_seconds() / 3600.0)
            else:
                placement.duration_hours = 0.0

    @api.depends('installed_date', 'pickup_date')
    def _compute_duration_hours_current(self):
        now = fields.Datetime.now()
        for placement in self:
            end = placement.pickup_date or now
            if placement.installed_date and end > placement.installed_date:
                placement.duration_hours_current = (
                    end - placement.installed_date).total_seconds() / 3600.0
            else:
                placement.duration_hours_current = 0.0

    # ------------------------------------------------------------------
    # reading_overdue: compute + search (spec section 5.2 / 9.4)
    # ------------------------------------------------------------------
    def _is_reading_overdue(self, at=None):
        self.ensure_one()
        if self.state != 'active':
            return False
        reference = self.last_reading_date or self.installed_date
        if not reference:
            return False
        moment = at or fields.Datetime.now()
        return moment > reference + timedelta(
            hours=self.reading_interval_hours or 48)

    @api.depends('state', 'last_reading_date', 'installed_date',
                 'reading_interval_hours', 'reading_ids.date')
    def _compute_reading_overdue(self):
        now = fields.Datetime.now()
        for placement in self:
            placement.reading_overdue = placement._is_reading_overdue(at=now)

    def _search_reading_overdue(self, operator, value):
        # Odoo 19+ normalizes ('flag', '=', True) to
        # ('flag', 'in', [True]) before calling this method.
        wanted_check = _flag_search_wanted(operator, value)
        if wanted_check is None or wanted_check == 'none':
            # Safe neutral domain instead of failing view installation.
            return [('id', 'in', [])]
        if wanted_check == 'all':
            return []
        # Raw SQL on purpose: a nested self.search() here returns
        # nothing on Odoo 19+ (searches during search compilation
        # are short-circuited by the new ORM). last_reading_date is
        # a stored compute, so its column is reliable here.
        # flush_all() first: the 19 ORM defers INSERTs, and raw SQL
        # would not see not-yet-flushed records (e.g. in tests).
        self.env.flush_all()
        now = fields.Datetime.now()
        company_ids = tuple(self.env.companies.ids) or (0,)
        self.env.cr.execute(
            "SELECT id, COALESCE(last_reading_date, installed_date), "
            "reading_interval_hours FROM restoration_placement "
            "WHERE state = 'active' AND company_id IN %s",
            (company_ids,))
        overdue_ids = [
            row_id for row_id, reference, interval in self.env.cr.fetchall()
            if reference and now > reference + timedelta(
                hours=interval or 48)
        ]
        if wanted_check:
            return [('id', 'in', overdue_ids)]
        return [('id', 'not in', overdue_ids)]

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('equipment_id', 'state', 'job_id')
    def _check_equipment_coherence(self):
        for placement in self:
            if placement.job_id and placement.equipment_id \
                    and placement.equipment_id.company_id != placement.job_id.company_id:
                raise ValidationError(_(
                    'L\'équipement %(equipment)s appartient à une autre '
                    'société que le dossier %(job)s : la pose est refusée.',
                    equipment=placement.equipment_id.display_name,
                    job=placement.job_id.name))
            if placement.state != 'active':
                continue
            other_active = self.env['restoration.placement'].search([
                ('equipment_id', '=', placement.equipment_id.id),
                ('state', '=', 'active'),
                ('id', '!=', placement.id),
            ], limit=1)
            if other_active:
                raise ValidationError(_(
                    'L\'équipement %(equipment)s est déjà déployé '
                    '(dossier %(job)s) : un équipement ne peut être '
                    'actif que sur un seul chantier.',
                    equipment=placement.equipment_id.name,
                    job=other_active.job_id.name or other_active.job_id.id))
            if placement.equipment_id.state != 'in_stock':
                raise ValidationError(_(
                    'L\'équipement %(equipment)s n\'est pas en stock '
                    '(état : %(state)s) : il ne peut pas être posé.',
                    equipment=placement.equipment_id.name,
                    state=placement.equipment_id.state))

    @api.constrains('pickup_date', 'installed_date', 'state',
                    'reading_interval_hours')
    def _check_dates_and_interval(self):
        for placement in self:
            interval = placement.reading_interval_hours or 0
            if interval < 1 or interval > 720:
                raise ValidationError(_(
                    'L\'intervalle de relevé doit être compris entre 1 '
                    'et 720 heures.'))
            if placement.state == 'retrieved' and not placement.pickup_date:
                raise ValidationError(_(
                    'Un placement repris doit porter sa date de reprise.'))
            if placement.state == 'active' and placement.pickup_date:
                raise ValidationError(_(
                    'Un placement actif ne peut pas porter de date de '
                    'reprise : reprenez d\'abord le matériel.'))
            if placement.pickup_date and placement.installed_date \
                    and placement.pickup_date < placement.installed_date:
                raise ValidationError(_(
                    'La date de reprise ne peut pas précéder la date de pose.'))

    # ------------------------------------------------------------------
    # Create / write / unlink hooks: equipment synchronisation
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        # Pre-create guards: the partial unique index and the CHECK
        # constraint would otherwise surface as raw SQL errors before
        # the @api.constrains validation gets a chance to run.
        seen_active = set()
        for vals in vals_list:
            interval = vals.get('reading_interval_hours')
            if interval is not None and not (1 <= interval <= 720):
                raise ValidationError(_(
                    'L\'intervalle de relevé doit être compris entre 1 '
                    'et 720 heures.'))
            equipment_id = vals.get('equipment_id')
            state = vals.get('state') or 'active'
            if equipment_id and state == 'active':
                if equipment_id in seen_active:
                    raise ValidationError(_(
                        'Un équipement ne peut être actif que sur un '
                        'seul chantier à la fois.'))
                seen_active.add(equipment_id)
                if self.search([
                        ('equipment_id', '=', equipment_id),
                        ('state', '=', 'active')], limit=1):
                    raise ValidationError(_(
                        'L\'équipement est déjà déployé : un équipement '
                        'ne peut être actif que sur un seul chantier.'))
        # Nested creation from a job form: inherit behaviour is handled
        # by the related company; the equipment synchronisation below
        # runs once the records exist.
        records = super().create(vals_list)
        records.mapped('equipment_id')._sync_state_from_placements()
        return records

    def write(self, vals):
        # pickup_date correction after retrieval is manager-only; the
        # physical retrieval itself goes through action_retrieve which
        # sets the internal context flag.
        if 'pickup_date' in vals \
                and not self.env.context.get('restoration_retrieve') \
                and not _is_restoration_manager(self.env):
            targets = self.filtered(lambda p: p.state == 'retrieved')
            if targets:
                raise AccessError(_(
                    'Seul un manager peut corriger la date de reprise '
                    'd\'un placement déjà repris.'))
        equipments_before = self.mapped('equipment_id')
        result = super().write(vals)
        equipments_after = self.mapped('equipment_id')
        (equipments_before | equipments_after)._sync_state_from_placements()
        return result

    def unlink(self):
        for placement in self:
            if placement.state == 'active':
                raise UserError(_(
                    'Un placement actif ne peut pas être supprimé : '
                    'reprenez d\'abord le matériel du placement %(name)s.',
                    name=placement.name or placement.id))
            if placement.reading_ids:
                raise UserError(_(
                    'Le placement %(name)s a des relevés : son historique '
                    'de preuve est conservé et il ne peut pas être supprimé.',
                    name=placement.name or placement.id))
        equipments = self.mapped('equipment_id')
        result = super().unlink()
        equipments._sync_state_from_placements()
        return result

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------
    def action_retrieve(self):
        for placement in self:
            if placement.state != 'active':
                raise UserError(_(
                    'Ce placement a déjà été repris le %(date)s.',
                    date=placement.pickup_date or ''))
            placement.with_context(restoration_retrieve=True).write({
                'state': 'retrieved',
                'pickup_date': fields.Datetime.now(),
                'retrieved_by_id': self.env.user.id,
            })
            # write() already synchronises the equipment.
        return True

    # ------------------------------------------------------------------
    # Cron: overdue readings (spec section 13.3)
    # ------------------------------------------------------------------
    def _restoration_open_activity_domain(self, res_model, res_id, summary):
        activity = self.env['mail.activity']
        domain = [
            ('res_model', '=', res_model),
            ('res_id', '=', res_id),
            ('summary', '=', summary),
        ]
        activity_fields = activity._fields
        if 'date_done' in activity_fields:
            domain.append(('date_done', '=', False))
        elif 'done_date' in activity_fields:
            domain.append(('done_date', '=', False))
        if 'active' in activity_fields:
            domain.append(('active', '=', True))
        return domain

    def _create_restoration_activity(self, res_model, record, summary, note, user):
        activity = self.env['mail.activity']
        existing = activity.search(
            self._restoration_open_activity_domain(res_model, record.id, summary),
            limit=1)
        if existing:
            return False
        activity_type = self.env.ref(
            'mail.mail_activity_data_todo', raise_if_not_found=False)
        vals = {
            'summary': summary,
            'note': note,
            'date_deadline': fields.Date.context_today(self),
            'user_id': user.id if user else False,
            'res_id': record.id,
        }
        if activity_type:
            vals['activity_type_id'] = activity_type.id
        if 'res_model_id' in activity._fields:
            vals['res_model_id'] = self.env['ir.model']._get_id(res_model)
        elif 'res_model' in activity._fields:
            vals['res_model'] = res_model
        activity.create(vals)
        return True

    @api.model
    def cron_alert_reading_overdue_placements(self):
        now = fields.Datetime.now()
        placements = self.search([('state', '=', 'active')])
        overdue = placements.filtered(
            lambda placement: placement._is_reading_overdue(at=now))
        for placement in overdue:
            reference = placement.last_reading_date or placement.installed_date
            note = _(
                '<p>Relevé manquant pour le placement %(name)s '
                '(dossier %(job)s, équipement %(equipment)s '
                '[%(serial)s]). Dernière référence relevée/posée : '
                '%(reference)s. Intervalle attendu : %(interval)s h.</p>',
                name=placement.name or placement.id,
                job=placement.job_id.name or placement.job_id.id,
                equipment=placement.equipment_id.name or '',
                serial=placement.equipment_id.serial_number or '',
                reference=reference or '-',
                interval=placement.reading_interval_hours or 48)
            assignee = placement.job_id.user_id or placement.installed_by_id
            self._create_restoration_activity(
                'restoration.placement', placement,
                _('Relevé manquant'), note, assignee)
        return True

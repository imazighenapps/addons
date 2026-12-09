# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

Command = fields.Command

# --- Documented cron thresholds (no ir.config_parameter, §11/§17) ------
ALERT_MOUNTING_DAYS = (7, 2)
ALERT_UNRETURNED_HOURS = 48

# States before assembly: mounting-window alerts and overdue search.
PRE_MOUNTING_STATES = (
    'draft', 'packed', 'in_transit_out', 'assembling',
)
# States reserving cases and requiring crews (spec §13.3/§17.2).
RESERVING_STATES = (
    'packed', 'in_transit_out', 'assembling', 'assembled', 'live',
    'dismantling', 'returned_check',
)
MOUNTING_CREW_STATES = (
    'assembling', 'assembled', 'live', 'dismantling', 'returned_check',
    'closed',
)
DISMANTLING_CREW_STATES = (
    'dismantling', 'returned_check', 'closed',
)
INVOICE_ALLOWED_STATES = (
    'assembled', 'live', 'dismantling', 'returned_check', 'closed',
)
DEPLOYMENT_STATES = (
    'draft', 'packed', 'in_transit_out', 'assembling', 'assembled',
    'live', 'dismantling', 'returned_check', 'closed',
)


def _ref_id(value):
    """Extract a record id from a create() value (int or x2many tuple)."""
    if not value:
        return False
    if isinstance(value, (list, tuple)):
        return value[1] if len(value) > 1 else False
    return getattr(value, 'id', value)


def _is_manager(env):
    if env.su:
        return True
    try:
        return env.user.has_group(
            'exhibition_stand_manager.group_manager')
    except Exception:  # pragma: no cover - group not loaded yet
        return False


def _flag_search_wanted(operator, value):
    """Resolve a boolean-flag search leaf to True/False/'all'/'none'.

    Odoo 18 calls search methods with ('=', True); Odoo 19+ normalizes
    boolean equality to ('in', [True]) beforehand, so 'in'/'not in'
    must be handled too.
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
        has_true = any(bool(item) for item in values)
        has_false = any(not bool(item) for item in values)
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


class ExhibitionDeployment(models.Model):
    _name = 'exhibition.deployment'
    _description = 'Déploiement stand sur un salon'
    _order = 'mounting_start, id'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')
    stand_id = fields.Many2one(
        'exhibition.stand', string='Stand', required=True, index=True,
        ondelete='restrict', check_company=True)
    show_id = fields.Many2one(
        'exhibition.show', string='Salon', required=True, index=True,
        ondelete='restrict', check_company=True)
    responsible_user_id = fields.Many2one(
        'res.users', string='Responsable', required=True, index=True,
        default=lambda self: self.env.user, check_company=False,
        help='Affectataire des activités d\'alerte.')
    mounting_crew_ids = fields.Many2many(
        'res.users', string='Équipage montage',
        relation='exhibition_deployment_crew_mounting_rel',
        column1='deployment_id', column2='user_id', check_company=False)
    dismantling_crew_ids = fields.Many2many(
        'res.users', string='Équipage démontage',
        relation='exhibition_deployment_crew_dismantling_rel',
        column1='deployment_id', column2='user_id', check_company=False)
    case_ids = fields.Many2many(
        'exhibition.packing.case', string='Caisses du déploiement',
        relation='exhibition_deployment_packing_case_rel',
        column1='deployment_id', column2='packing_case_id',
        check_company=True)
    state = fields.Selection(
        [('draft', 'Brouillon'),
         ('packed', 'Colisé'),
         ('in_transit_out', 'En transit aller'),
         ('assembling', 'Montage en cours'),
         ('assembled', 'Monté'),
         ('live', 'En service'),
         ('dismantling', 'Démontage'),
         ('returned_check', 'Contrôle retour'),
         ('closed', 'Clos')],
        string='État', required=True, default='draft', index=True,
        readonly=True, copy=False)
    transport_out_date = fields.Datetime(string='Transport aller le')
    transport_return_date = fields.Datetime(string='Transport retour le')
    mounting_start = fields.Datetime(
        string='Début de montage', related='show_id.mounting_start',
        store=True, readonly=True)
    mounting_end = fields.Datetime(
        string='Fin de montage', related='show_id.mounting_end',
        store=True, readonly=True)
    dismantling_start = fields.Datetime(
        string='Début de démontage', related='show_id.dismantling_start',
        store=True, readonly=True)
    dismantling_end = fields.Datetime(
        string='Fin de démontage', related='show_id.dismantling_end',
        store=True, readonly=True)
    show_stand_number = fields.Char(
        string='N° de stand alloué',
        related='show_id.allocated_stand_number', store=False,
        readonly=True)
    checklist_line_ids = fields.One2many(
        'exhibition.deployment.checklist.line', 'deployment_id',
        string='Checklists')
    damage_line_ids = fields.One2many(
        'exhibition.deployment.damage.line', 'deployment_id',
        string='Avaries')
    service_line_ids = fields.One2many(
        'exhibition.deployment.service.line', 'deployment_id',
        string='Services facturables')
    packing_is_complete = fields.Boolean(
        string='Colisage complet',
        compute='_compute_packing_status', readonly=True)
    packing_gap_summary = fields.Char(
        string='Manques de colisage',
        compute='_compute_packing_status', readonly=True)
    has_open_damage = fields.Boolean(
        string='Avaries ouvertes', compute='_compute_damage_totals',
        store=True, readonly=True)
    open_damage_count = fields.Integer(
        string='Avaries ouvertes (nb)', compute='_compute_damage_totals',
        store=True, readonly=True)
    damage_total = fields.Monetary(
        string='Total avaries', compute='_compute_damage_totals',
        store=True, readonly=True, currency_field='currency_id')
    services_total = fields.Monetary(
        string='Total services', compute='_compute_service_totals',
        store=True, readonly=True, currency_field='currency_id')
    uninvoiced_services_total = fields.Monetary(
        string='Services non facturés HT',
        compute='_compute_service_totals', store=True, readonly=True,
        currency_field='currency_id')
    is_mounting_overdue = fields.Boolean(
        string='Fenêtre de montage dépassée',
        compute='_compute_is_mounting_overdue',
        search='_search_is_mounting_overdue')
    client_signed_by_name = fields.Char(
        string='Réception signée par',
        help='Nom du représentant du client ayant réceptionné le stand '
             '(déclaration saisie, pas une signature électronique).')
    client_signed_by_user_id = fields.Many2one(
        'res.users', string='Chef d\'équipe (réception)',
        ondelete='set null', check_company=False,
        help='Chef d\'équipe ayant recueilli la réception déclarée.')
    client_signed_at = fields.Datetime(string='Réception déclarée le')
    reception_notes = fields.Text(string='Réserves à la réception')
    currency_id = fields.Many2one(
        'res.currency', string='Devise',
        related='company_id.currency_id', store=False)
    active = fields.Boolean(string='Actif', default=True)

    _sql_constraints = [
        ('exhibition_deployment_stand_show_company_unique',
         'UNIQUE(stand_id, show_id, company_id)',
         'Ce stand est déjà déployé sur ce salon dans cette société.'),
    ]

    def _compute_display_name(self):
        for record in self:
            stand_name = record.stand_id.name or ''
            show_name = record.show_id.name or ''
            record.display_name = '%s — %s' % (stand_name, show_name)

    # ------------------------------------------------------------------
    # Creation: pre-creation duplicate guard + explicit post-create
    # coherence checks (m2m cache is empty during @api.constrains at
    # creation time, so case/crew rules run explicitly afterwards).
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        seen = set()
        for vals in vals_list:
            company_id = _ref_id(vals.get('company_id')) \
                or self.env.company.id
            key = (_ref_id(vals.get('stand_id')),
                   _ref_id(vals.get('show_id')), company_id)
            if key in seen:
                raise ValidationError(_(
                    'Même couple stand/salon en double dans le lot de '
                    'création pour cette société.'))
            seen.add(key)
            if key[0] and key[1]:
                # sudo(): existence check only, on caller-supplied
                # values (see exhibition.stand.create).
                existing = self.sudo().search([
                    ('stand_id', '=', key[0]),
                    ('show_id', '=', key[1]),
                    ('company_id', '=', key[2]),
                ], limit=1)
                if existing:
                    raise ValidationError(_(
                        'Ce stand est déjà déployé sur ce salon dans '
                        'cette société.'))
        records = super().create(vals_list)
        records._validate_cases_coherence()
        records._validate_crews_required()
        return records

    def write(self, vals):
        # State changes go through the workflow actions only (they set
        # the internal context flag); a direct write is refused so the
        # gates cannot be bypassed from the UI or the API.  Data/demo
        # loading (install_mode) keeps its direct state writes.
        if 'state' in vals \
                and not self.env.context.get('exhibition_allow_state') \
                and not self.env.context.get('install_mode'):
            for record in self:
                if record.state != vals['state']:
                    raise ValidationError(_(
                        'L\'état d\'un déploiement ne se modifie pas '
                        'directement : utilisez les boutons de workflow '
                        '(colisé, départ, montage, monté, réception, '
                        'mise en service, démontage, retour, clôture).'))
        result = super().write(vals)
        # Explicit post-write checks on the many2many fields: never
        # @api.constrains on an m2m (empty cache at validation time).
        if any(field_name in vals for field_name in (
                'case_ids', 'stand_id', 'company_id')):
            self._validate_cases_coherence()
        if 'case_ids' in vals:
            self._check_cases_exclusivity()
        if any(field_name in vals for field_name in (
                'state', 'mounting_crew_ids', 'dismantling_crew_ids')):
            self._validate_crews_required()
        return result

    def unlink(self):
        _check = getattr(self, 'check_access', None)
        if _check:
            _check('unlink')
        else:  # pragma: no cover - older versions fallback
            self.check_access_rights('unlink')
            self.check_access_rule('unlink')
        for deployment in self:
            if deployment.state != 'draft':
                raise ValidationError(_(
                    'Seul un déploiement en brouillon peut être '
                    'supprimé (« %(name)s », état %(state)s).',
                    name=deployment.display_name, state=deployment.state))
        return super().unlink()

    # ------------------------------------------------------------------
    # Explicit coherence checks (post-create / post-write)
    # ------------------------------------------------------------------
    def _validate_cases_coherence(self):
        for deployment in self:
            deployment.invalidate_recordset(['case_ids'])
            for case in deployment.case_ids:
                if case.company_id != deployment.company_id:
                    raise ValidationError(_(
                        'La caisse « %(code)s » appartient à une autre '
                        'société que le déploiement.',
                        code=case.case_code))
                if case.stand_id != deployment.stand_id:
                    raise ValidationError(_(
                        'La caisse « %(code)s » n\'appartient pas au '
                        'stand du déploiement.',
                        code=case.case_code))

    def _validate_crews_required(self):
        for deployment in self:
            deployment.invalidate_recordset(
                ['mounting_crew_ids', 'dismantling_crew_ids'])
            if deployment.state in MOUNTING_CREW_STATES \
                    and not deployment.mounting_crew_ids:
                raise ValidationError(_(
                    'Équipage de montage requis pour le déploiement '
                    '« %(name)s » : assignez au moins un technicien.',
                    name=deployment.display_name))
            if deployment.state in DISMANTLING_CREW_STATES \
                    and not deployment.dismantling_crew_ids:
                raise ValidationError(_(
                    'Équipage de démontage requis pour le déploiement '
                    '« %(name)s » : assignez au moins un technicien.',
                    name=deployment.display_name))

    def _check_cases_exclusivity(self, force=False):
        """One case on at most one reserving deployment per company."""
        for deployment in self:
            if not force and deployment.state not in RESERVING_STATES:
                continue
            if not deployment.case_ids:
                continue
            others = self.env['exhibition.deployment'].search([
                ('id', '!=', deployment.id),
                ('state', 'in', RESERVING_STATES),
                ('company_id', '=', deployment.company_id.id),
                ('case_ids', 'in', deployment.case_ids.ids),
            ])
            if others:
                shared = deployment.case_ids.filtered(
                    lambda case: case in others.mapped('case_ids'))
                codes = ', '.join(shared.mapped('case_code'))
                raise ValidationError(_(
                    'Caisse(s) déjà réservée(s) par un autre '
                    'déploiement en cours : %(codes)s.', codes=codes))

    # ------------------------------------------------------------------
    # Python constraints
    # ------------------------------------------------------------------
    @api.constrains('stand_id', 'show_id', 'company_id')
    def _check_company_coherence(self):
        for deployment in self:
            if deployment.company_id and deployment.stand_id \
                    and deployment.stand_id.company_id \
                    != deployment.company_id:
                raise ValidationError(_(
                    'Le stand « %(name)s » appartient à une autre '
                    'société que le déploiement.',
                    name=deployment.stand_id.name))
            if deployment.company_id and deployment.show_id \
                    and deployment.show_id.company_id != deployment.company_id:
                raise ValidationError(_(
                    'Le salon « %(name)s » appartient à une autre '
                    'société que le déploiement.',
                    name=deployment.show_id.name))

    @api.constrains('transport_out_date', 'transport_return_date')
    def _check_transport_dates(self):
        for deployment in self:
            if deployment.transport_out_date \
                    and deployment.transport_return_date \
                    and deployment.transport_return_date \
                    < deployment.transport_out_date:
                raise ValidationError(_(
                    'La date de transport retour ne peut pas précéder '
                    'la date de transport aller.'))

    # ------------------------------------------------------------------
    # Packing computation (the G1 gate relies on this helper, live)
    # ------------------------------------------------------------------
    def _get_packing_shortages(self):
        """Return {element record: missing quantity} for this deployment.

        Required elements are the stand elements whose condition is
        not 'retired'; packed quantities sum the packing lines of the
        cases selected on this deployment only.
        """
        self.ensure_one()
        packed = {}
        for line in self.case_ids.mapped('packing_line_ids'):
            packed[line.element_id] = packed.get(line.element_id, 0) \
                + (line.quantity or 0)
        required_elements = self.stand_id.element_ids.filtered(
            lambda element: element.condition != 'retired')
        shortages = {}
        for element in required_elements:
            missing = (element.quantity_required or 0) \
                - packed.get(element, 0)
            if missing > 0:
                shortages[element] = missing
        return shortages

    def _packing_is_complete(self):
        self.ensure_one()
        if not self.case_ids:
            return False
        if not self.stand_id.element_ids.filtered(
                lambda element: element.condition != 'retired'):
            return False
        return not self._get_packing_shortages()

    @api.depends('stand_id.element_ids.quantity_required',
                 'stand_id.element_ids.condition',
                 'case_ids.packing_line_ids.quantity',
                 'case_ids.packing_line_ids.element_id')
    def _compute_packing_status(self):
        for deployment in self:
            deployment.packing_is_complete = deployment._packing_is_complete()
            if deployment.packing_is_complete:
                deployment.packing_gap_summary = False
                continue
            shortages = deployment._get_packing_shortages()
            parts = [
                _('%(name)s : manque %(qty)s', name=element.name, qty=qty)
                for element, qty in sorted(
                    shortages.items(),
                    key=lambda item: (item[0].sequence or 0, item[0].id))
            ]
            deployment.packing_gap_summary = ' ; '.join(parts) or False

    # ------------------------------------------------------------------
    # Other computes
    # ------------------------------------------------------------------
    @api.depends('damage_line_ids', 'damage_line_ids.is_treated',
                 'damage_line_ids.repair_cost')
    def _compute_damage_totals(self):
        for deployment in self:
            open_lines = deployment.damage_line_ids.filtered(
                lambda line: not line.is_treated)
            deployment.open_damage_count = len(open_lines)
            deployment.has_open_damage = bool(open_lines)
            deployment.damage_total = sum(
                line.repair_cost or 0.0
                for line in deployment.damage_line_ids)

    @api.depends('service_line_ids', 'service_line_ids.subtotal',
                 'service_line_ids.invoice_line_id')
    def _compute_service_totals(self):
        for deployment in self:
            deployment.services_total = sum(
                line.subtotal or 0.0 for line in deployment.service_line_ids)
            deployment.uninvoiced_services_total = sum(
                line.subtotal or 0.0
                for line in deployment.service_line_ids
                if not line.invoice_line_id)

    @api.depends('state', 'mounting_end')
    def _compute_is_mounting_overdue(self):
        now = fields.Datetime.now()
        for deployment in self:
            deployment.is_mounting_overdue = bool(
                deployment.state in PRE_MOUNTING_STATES
                and deployment.mounting_end
                and deployment.mounting_end < now)

    def _search_is_mounting_overdue(self, operator, value):
        # Direct domain translation only (a nested search() inside a
        # search= method short-circuits to [] on Odoo 19+), and both
        # '=' and the 19-normalized 'in' forms are handled.
        wanted = _flag_search_wanted(operator, value)
        if wanted is None:
            raise UserError(_(
                'Opérateur « %(operator)s » non pris en charge pour la '
                'recherche « fenêtre de montage dépassée ».',
                operator=operator))
        if wanted == 'none':
            return [('id', 'in', [])]
        if wanted == 'all':
            return []
        now = fields.Datetime.now()
        if wanted:
            return [('state', 'in', PRE_MOUNTING_STATES),
                    ('mounting_end', '<', now)]
        return ['|', ('state', 'not in', PRE_MOUNTING_STATES),
                ('mounting_end', '>=', now)]

    # ------------------------------------------------------------------
    # Workflow actions (hard gates G1-G4, spec §14)
    # ------------------------------------------------------------------
    def _check_state(self, expected, action_label):
        if self.state != expected:
            raise UserError(_(
                '« %(action)s » n\'est possible qu\'à l\'étape '
                '« %(expected)s » (étape actuelle : %(actual)s).',
                action=action_label, expected=expected,
                actual=self.state))

    def _set_state(self, new_state):
        self.with_context(exhibition_allow_state=True).write(
            {'state': new_state})

    def action_pack(self):
        for deployment in self:
            deployment._check_state('draft', _('Marquer colisé'))
            # Gate G1 (packing completeness), measured live.
            if not deployment.case_ids:
                raise ValidationError(_(
                    'Colisage incomplet pour « %(name)s » : aucune '
                    'caisse sélectionnée sur le déploiement.',
                    name=deployment.display_name))
            required_elements = deployment.stand_id.element_ids.filtered(
                lambda element: element.condition != 'retired')
            if not required_elements:
                raise ValidationError(_(
                    'Colisage incomplet pour « %(name)s » : le stand '
                    'n\'a aucun élément requis (hors retraités).',
                    name=deployment.display_name))
            shortages = deployment._get_packing_shortages()
            if shortages:
                details = ' ; '.join(
                    _('%(name)s : manque %(qty)s (requis %(required)s, '
                      'colisé %(packed)s)',
                      name=element.name, qty=qty,
                      required=element.quantity_required or 0,
                      packed=(element.quantity_required or 0) - qty)
                    for element, qty in sorted(
                        shortages.items(),
                        key=lambda item: (item[0].sequence or 0, item[0].id)))
                raise ValidationError(_(
                    'Colisage incomplet pour « %(name)s » : %(details)s.',
                    name=deployment.display_name, details=details))
            deployment._check_cases_exclusivity(force=True)
            deployment._set_state('packed')
        return True

    def action_back_to_draft(self):
        if not _is_manager(self.env):
            raise AccessError(_(
                'Seul un manager exhibition peut repasser un '
                'déploiement en brouillon.'))
        for deployment in self:
            deployment._check_state('packed', _('Repasser en brouillon'))
            deployment._set_state('draft')
        return True

    def action_start_transit(self):
        for deployment in self:
            deployment._check_state(
                'packed', _('Départ transport aller'))
            deployment._set_state('in_transit_out')
        return True

    def action_start_assembly(self):
        for deployment in self:
            deployment._check_state(
                'in_transit_out', _('Débuter le montage'))
            deployment.invalidate_recordset(['mounting_crew_ids'])
            if not deployment.mounting_crew_ids:
                raise ValidationError(_(
                    'Équipage de montage requis pour débuter le '
                    'montage de « %(name)s ».',
                    name=deployment.display_name))
            deployment._set_state('assembling')
        return True

    def action_mark_assembled(self):
        for deployment in self:
            deployment._check_state('assembling', _('Marquer monté'))
            # Gate G2 (mandatory assembly checklist).
            mandatory = deployment.checklist_line_ids.filtered(
                lambda line: line.kind == 'montage' and line.is_mandatory)
            if not mandatory:
                raise UserError(_(
                    'Montage incomplet pour « %(name)s » : aucune étape '
                    'de montage obligatoire dans la checklist. Générez '
                    'les checklists standard avant de marquer monté.',
                    name=deployment.display_name))
            pending = mandatory.filtered(lambda line: not line.is_done)
            if pending:
                raise UserError(_(
                    'Checklist de montage incomplète pour '
                    '« %(name)s » : étape(s) obligatoire(s) non '
                    'cochée(s) : %(names)s.',
                    name=deployment.display_name,
                    names=', '.join(pending.mapped('name'))))
            deployment._set_state('assembled')
        return True

    def action_sign_reception(self):
        for deployment in self:
            deployment._check_state(
                'assembled', _('Signer la réception'))
            if not deployment.client_signed_by_name \
                    or not deployment.client_signed_by_user_id:
                raise UserError(_(
                    'Réception du déploiement « %(name)s » : '
                    'renseignez le nom du représentant du client et le '
                    'chef d\'équipe ayant recueilli la réception '
                    'déclarée avant de signer.',
                    name=deployment.display_name))
            deployment.write(
                {'client_signed_at': fields.Datetime.now()})
        return True

    def action_start_live(self):
        for deployment in self:
            deployment._check_state(
                'assembled', _('Mettre en service'))
            # Gate G4 (declared signed reception complete).
            if not deployment.client_signed_by_name \
                    or not deployment.client_signed_by_user_id \
                    or not deployment.client_signed_at:
                raise UserError(_(
                    'Mise en service refusée pour « %(name)s » : la '
                    'réception déclarée signée est incomplète (nom du '
                    'représentant du client, chef d\'équipe et date '
                    'requis).',
                    name=deployment.display_name))
            deployment._set_state('live')
        return True

    def action_start_dismantling(self):
        for deployment in self:
            deployment._check_state(
                'live', _('Débuter le démontage'))
            deployment.invalidate_recordset(['dismantling_crew_ids'])
            if not deployment.dismantling_crew_ids:
                raise ValidationError(_(
                    'Équipage de démontage requis pour débuter le '
                    'démontage de « %(name)s ».',
                    name=deployment.display_name))
            deployment._set_state('dismantling')
        return True

    def action_returned_check(self):
        for deployment in self:
            deployment._check_state(
                'dismantling', _('Retour atelier — contrôle'))
            deployment._set_state('returned_check')
        return True

    def action_close(self):
        if not _is_manager(self.env):
            raise AccessError(_(
                'Seule une personne du groupe manager exhibition peut '
                'clôturer un déploiement.'))
        for deployment in self:
            deployment._check_state(
                'returned_check', _('Clôturer'))
            # Gate G3 (no open damage).
            open_lines = deployment.damage_line_ids.filtered(
                lambda line: not line.is_treated)
            if open_lines:
                raise UserError(_(
                    'Clôture refusée pour « %(name)s » : %(count)s '
                    'avarie(s) encore ouverte(s) malgré le traitement '
                    'requis avant clôture.',
                    name=deployment.display_name,
                    count=len(open_lines)))
            deployment._set_state('closed')
        return True

    def action_generate_standard_checklists(self):
        montage_steps = [
            (10, _('Vérifier la stabilité de la structure et les '
                   'fixations au sol'), True),
            (20, _('Contrôler l\'installation électrique et la '
                   'sécurité'), True),
            (30, _('Tester l\'éclairage et l\'audiovisuel'), True),
            (40, _('Vérifier la pose des graphiques et visuels'), True),
            (50, _('Photo de contrôle du stand monté'), False),
        ]
        dismantling_steps = [
            (10, _('Débrancher l\'électricité en sécurité'), True),
            (20, _('Démonter graphiques et équipements audiovisuels'),
             True),
            (30, _('Compter les éléments avant colisage retour'), True),
            (40, _('Sceller les caisses de retour'), True),
        ]
        line_model = self.env['exhibition.deployment.checklist.line']
        for deployment in self:
            vals_list = []
            kinds = set(deployment.checklist_line_ids.mapped('kind'))
            if 'montage' not in kinds:
                vals_list += [{
                    'deployment_id': deployment.id,
                    'kind': 'montage',
                    'sequence': sequence,
                    'name': name,
                    'is_mandatory': mandatory,
                } for sequence, name, mandatory in montage_steps]
            if 'dismantling' not in kinds:
                vals_list += [{
                    'deployment_id': deployment.id,
                    'kind': 'dismantling',
                    'sequence': sequence,
                    'name': name,
                    'is_mandatory': mandatory,
                } for sequence, name, mandatory in dismantling_steps]
            if vals_list:
                line_model.create(vals_list)
        return True

    # ------------------------------------------------------------------
    # Billing: idempotent draft invoice from uninvoiced service lines
    # ------------------------------------------------------------------
    def _get_invoice_account(self, line):
        account_model = self.env['account.account']
        product = line.product_id
        if product:
            product_company = product.with_company(self.company_id)
            account = product_company.property_account_income_id
            if account:
                return account
            category = product_company.product_tmpl_id.categ_id
            if category:
                # Odoo 18 category field name, with legacy fallback.
                account = getattr(
                    category.with_company(self.company_id),
                    'property_account_income_categ_id', False) or getattr(
                    category.with_company(self.company_id),
                    'property_account_income_id', False)
                if account:
                    return account
        # Odoo 17+: account.account links companies via company_ids
        # (m2m); there is no company_id field anymore.
        accounts = account_model.search([
            ('company_ids', '=', self.company_id.id),
        ])

        def _is_income(account):
            if account._fields.get('internal_group') \
                    and account.internal_group == 'income':
                return True
            account_type = getattr(account, 'account_type', False) \
                or getattr(account, 'type', False)
            return account_type in ('income', 'income_other', 'revenue')

        income_accounts = accounts.filtered(_is_income)
        if not income_accounts:
            raise UserError(_(
                'Aucun compte de revenu n\'existe pour la société '
                '%(company)s : configurez un compte de produits/'
                'revenus avant de facturer.',
                company=self.company_id.name))
        return income_accounts.sorted(key=lambda acc: (acc.code or '', acc.id))[:1]

    def action_create_invoice(self):
        if not _is_manager(self.env):
            raise AccessError(_(
                'Seule une personne du groupe manager exhibition peut '
                'facturer les services d\'un déploiement.'))
        created_moves = self.env['account.move']
        for deployment in self:
            if deployment.state not in INVOICE_ALLOWED_STATES:
                raise UserError(_(
                    'Facturation impossible pour « %(name)s » à '
                    'l\'étape %(state)s : les services sont facturables '
                    'dès le stand monté (réception déclarée).',
                    name=deployment.display_name, state=deployment.state))
            eligible = deployment.service_line_ids.filtered(
                lambda line: not line.invoice_line_id
            ).sorted(key=lambda line: (line.sequence or 0, line.id))
            if not eligible:
                # Idempotence criterion: invoice_line_id=False.  A
                # second call creates nothing and just notifies.
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Facturation'),
                        'message': _(
                            'Aucune ligne de service non facturée à '
                            'facturer pour ce déploiement.'),
                        'type': 'warning',
                        'sticky': False,
                    },
                }
            journal = self.env['account.journal'].search([
                ('type', '=', 'sale'),
                ('company_id', '=', deployment.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_(
                    'Aucun journal de vente pour la société '
                    '%(company)s : créez-en un avant de facturer.',
                    company=deployment.company_id.name))
            # Resolve every income account BEFORE creating the move, so
            # a missing account never leaves an orphan invoice.
            line_vals_list = []
            for line in eligible:
                account = deployment._get_invoice_account(line)
                line_vals_list.append({
                    'product_id': line.product_id.id or False,
                    'name': line.name or line.product_id.name,
                    'quantity': line.quantity,
                    'price_unit': line.price_unit,
                    'account_id': account.id,
                    'tax_ids': [Command.clear()],
                })
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                # The billed partner is the stand owner client, never
                # the show organizer (§16).
                'partner_id': deployment.stand_id.partner_id.id,
                'company_id': deployment.company_id.id,
                'currency_id': deployment.currency_id.id
                or deployment.company_id.currency_id.id,
                'journal_id': journal.id,
                'invoice_date': fields.Date.today(),
                'invoice_origin': deployment.display_name,
                'invoice_line_ids': [
                    Command.create(vals) for vals in line_vals_list],
            })
            created_moves |= move
            move_lines = move.invoice_line_ids.sorted(
                key=lambda move_line: (move_line.sequence or 0,
                                       move_line.id))
            for line, move_line in zip(eligible, move_lines):
                line.write({'invoice_line_id': move_line.id})
        if len(created_moves) == 1:
            move = created_moves
            return {
                'type': 'ir.actions.act_window',
                'name': _('Facture'),
                'res_model': 'account.move',
                'res_id': move.id,
                'view_mode': 'form',
                'views': [(False, 'form')],
                'target': 'current',
            }
        return True

    # ------------------------------------------------------------------
    # Daily crons (§17): ORM only, constants as thresholds, activity
    # anti-duplication on the exact summary marker (dates included).
    # ------------------------------------------------------------------
    @api.model
    def _get_alert_user(self, deployment, crew=False):
        user = deployment.responsible_user_id
        if user and user.active:
            return user
        if crew:
            active_crew = crew.filtered(lambda crew_user: crew_user.active)
            if active_crew:
                return active_crew[0]
        return self.env.user

    @api.model
    def _schedule_alert_activity(self, deployment, summary, deadline,
                                 assignee, note):
        activity_model = self.env['mail.activity']
        existing = activity_model.search([
            ('res_model', '=', 'exhibition.deployment'),
            ('res_id', '=', deployment.id),
            ('summary', '=', summary),
        ], limit=1)
        if existing:
            return False
        activity_type = self.env.ref(
            'mail.mail_activity_data_todo', raise_if_not_found=False) \
            or self.env['mail.activity.type'].search([], limit=1)
        vals = {
            'summary': summary,
            'note': note,
            'date_deadline': deadline,
            'user_id': assignee.id if assignee else False,
            'res_id': deployment.id,
        }
        if activity_type:
            vals['activity_type_id'] = activity_type.id
        if 'res_model_id' in activity_model._fields:
            vals['res_model_id'] = self.env['ir.model']._get_id(
                'exhibition.deployment')
        elif 'res_model' in activity_model._fields:
            vals['res_model'] = 'exhibition.deployment'
        activity_model.create(vals)
        return True

    @api.model
    def _cron_alert_mounting_windows(self):
        now = fields.Datetime.now()
        today = fields.Date.today()
        alert_days = sorted(ALERT_MOUNTING_DAYS, reverse=True)
        j7_days, j2_days = alert_days[0], alert_days[-1]
        candidates = self.search([
            ('state', 'in', PRE_MOUNTING_STATES),
        ])
        for deployment in candidates:
            if not deployment.mounting_end:
                continue
            if deployment.mounting_end < now:
                summary = _(
                    '[Fenêtre dépassée] Montage : %(show)s (%(end)s)',
                    show=deployment.show_id.name,
                    end=fields.Datetime.to_string(deployment.mounting_end))
                deadline = today
            elif deployment.mounting_start \
                    and deployment.mounting_start <= now + timedelta(days=j2_days):
                summary = _(
                    '[J-2] Montage imminent : %(show)s (%(start)s)',
                    show=deployment.show_id.name,
                    start=fields.Datetime.to_string(deployment.mounting_start))
                deadline_date = (
                    deployment.mounting_start
                    - timedelta(days=j2_days)).date()
                deadline = max(deadline_date, today)
            elif deployment.mounting_start \
                    and deployment.mounting_start <= now + timedelta(days=j7_days):
                summary = _(
                    '[J-7] Montage à préparer : %(show)s (%(start)s)',
                    show=deployment.show_id.name,
                    start=fields.Datetime.to_string(deployment.mounting_start))
                deadline_date = (
                    deployment.mounting_start
                    - timedelta(days=j7_days)).date()
                deadline = max(deadline_date, today)
            else:
                continue
            assignee = self._get_alert_user(
                deployment, deployment.mounting_crew_ids)
            note = _(
                '<p>Montage du stand %(stand)s sur le salon %(show)s : '
                'fenêtre %(start)s → %(end)s.</p>',
                stand=deployment.stand_id.name,
                show=deployment.show_id.name,
                start=fields.Datetime.to_string(
                    deployment.mounting_start or now),
                end=fields.Datetime.to_string(deployment.mounting_end))
            self._schedule_alert_activity(
                deployment, summary, deadline, assignee, note)
        return True

    @api.model
    def _cron_alert_unreturned_cases(self):
        now = fields.Datetime.now()
        threshold = now - timedelta(hours=ALERT_UNRETURNED_HOURS)
        today = fields.Date.today()
        candidates = self.search([
            ('state', 'in', ('assembled', 'live', 'dismantling')),
            ('case_ids', '!=', False),
            ('dismantling_end', '<=', threshold),
        ])
        for deployment in candidates:
            summary = _(
                '[Caisse non restituée] Retour : %(show)s '
                '(fin démontage %(end)s)',
                show=deployment.show_id.name,
                end=fields.Datetime.to_string(
                    deployment.dismantling_end))
            assignee = self._get_alert_user(
                deployment, deployment.dismantling_crew_ids)
            note = _(
                '<p>Les caisses du déploiement %(name)s ne sont pas '
                'revenues : fin de démontage le %(end)s.</p>',
                name=deployment.display_name,
                end=fields.Datetime.to_string(
                    deployment.dismantling_end))
            self._schedule_alert_activity(
                deployment, summary, today, assignee, note)
        return True

    @api.model
    def _cron_sync_stand_and_case_states(self):
        stands = self.env['exhibition.stand'].search([
            ('active', '=', True),
        ])
        for stand in stands:
            stand.invalidate_recordset(['stand_state'])
            # Reading the stored compute forces its recomputation.
            _ = stand.stand_state
        cases = self.env['exhibition.packing.case'].search([
            ('active', '=', True),
        ])
        for case in cases:
            case.invalidate_recordset(['case_state'])
            _ = case.case_state
        return True

    # ------------------------------------------------------------------
    # Dashboard data (§18): exactly 12 root keys, current company,
    # ORM only, JSON-serializable values.
    # ------------------------------------------------------------------
    @api.model
    def get_dashboard_data(self):
        company = self.env.company
        now = fields.Datetime.now()
        now_text = fields.Datetime.to_string(now)
        week_limit = now + timedelta(days=7)

        def _dt(value):
            return fields.Datetime.to_string(value) if value else ''

        deployments_by_state = {}
        for state_value, _label in self._fields['state'].selection:
            deployments_by_state[state_value] = self.search_count([
                ('company_id', '=', company.id),
                ('state', '=', state_value),
            ])

        upcoming = self.search([
            ('company_id', '=', company.id),
            ('state', 'in', PRE_MOUNTING_STATES),
            ('mounting_start', '>=', now),
        ], order='mounting_start asc, id asc', limit=20)
        upcoming_windows = [{
            'deployment_id': deployment.id,
            'stand_name': deployment.stand_id.name or '',
            'show_name': deployment.show_id.name or '',
            'stand_number': deployment.show_stand_number or '',
            'mounting_start': _dt(deployment.mounting_start),
            'mounting_end': _dt(deployment.mounting_end),
            'state': deployment.state or '',
            'responsible_name': deployment.responsible_user_id.name or '',
        } for deployment in upcoming]

        active_deployments = self.search([
            ('company_id', '=', company.id),
            ('state', '!=', 'closed'),
        ], order='mounting_start asc, id asc', limit=100)
        active_items = [{
            'deployment_id': deployment.id,
            'stand_name': deployment.stand_id.name or '',
            'show_name': deployment.show_id.name or '',
            'state': deployment.state or '',
            'mounting_start': _dt(deployment.mounting_start),
            'mounting_end': _dt(deployment.mounting_end),
            'dismantling_start': _dt(deployment.dismantling_start),
            'dismantling_end': _dt(deployment.dismantling_end),
            'open_damage_count': deployment.open_damage_count or 0,
            'packing_is_complete': bool(deployment.packing_is_complete),
        } for deployment in active_deployments]

        stand_model = self.env['exhibition.stand']
        return {
            'company_id': company.id,
            'company_name': company.name or '',
            'generated_at': now_text,
            'stand_count_at_workshop': stand_model.search_count([
                ('company_id', '=', company.id),
                ('stand_state', '=', 'at_workshop'),
            ]),
            'stand_count_in_transit': stand_model.search_count([
                ('company_id', '=', company.id),
                ('stand_state', '=', 'in_transit'),
            ]),
            'stand_count_at_show': stand_model.search_count([
                ('company_id', '=', company.id),
                ('stand_state', '=', 'at_show'),
            ]),
            'stand_count_in_returned_check': stand_model.search_count([
                ('company_id', '=', company.id),
                ('stand_state', '=', 'returned_check'),
            ]),
            'open_damage_count': self.env[
                'exhibition.deployment.damage.line'].search_count([
                    ('company_id', '=', company.id),
                    ('is_treated', '=', False),
                ]),
            'mounting_deadlines_next_7_days': self.search_count([
                ('company_id', '=', company.id),
                ('state', 'in', PRE_MOUNTING_STATES),
                ('mounting_start', '>=', now),
                ('mounting_start', '<=', week_limit),
            ]),
            'deployments_by_state': deployments_by_state,
            'upcoming_mounting_windows': upcoming_windows,
            'active_deployments': active_items,
        }

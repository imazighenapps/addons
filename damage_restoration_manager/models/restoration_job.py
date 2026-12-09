# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

Command = fields.Command


def _is_manager(env):
    if env.su:
        return True
    try:
        return env.user.has_group(
            'damage_restoration_manager.group_restoration_manager')
    except Exception:  # pragma: no cover - group not loaded yet
        return False


def _is_restoration_user(env):
    if env.su:
        return True
    try:
        return env.user.has_group(
            'damage_restoration_manager.group_restoration_user')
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


class RestorationJob(models.Model):
    _name = 'restoration.job'
    _description = 'Dossier de restauration après sinistre'
    _order = 'incident_date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Référence', default='/', required=True, readonly=True, copy=False)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')
    currency_id = fields.Many2one(
        'res.currency', string='Devise', related='company_id.currency_id',
        store=True, readonly=True)
    partner_id = fields.Many2one(
        'res.partner', string='Client', required=True, index=True,
        tracking=True, check_company=False)
    payer_partner_id = fields.Many2one(
        'res.partner', string='Payeur', index=True, tracking=True,
        check_company=False,
        help='Vide = facturer le client.')
    site_name = fields.Char(string='Site')
    site_street = fields.Char(string='Rue du site')
    site_city = fields.Char(string='Ville du site')
    site_zip = fields.Char(string='Code postal du site')
    site_country_id = fields.Many2one(
        'res.country', string='Pays du site')
    incident_type = fields.Selection(
        [('water', 'Eau'),
         ('fire', 'Incendie'),
         ('smoke', 'Fumée'),
         ('mold', 'Moisissure'),
         ('other', 'Autre')],
        string='Type d\'incident', required=True, index=True)
    incident_date = fields.Datetime(
        string='Date de constat', required=True, default=fields.Datetime.now,
        index=True)
    urgency = fields.Selection(
        [('low', 'Basse'),
         ('normal', 'Normale'),
         ('high', 'Haute'),
         ('emergency', 'Urgence')],
        string='Urgence', required=True, default='normal', index=True,
        tracking=True)
    stage = fields.Selection(
        [('intake', 'Admission'),
         ('assessment', 'Évaluation'),
         ('in_progress', 'En cours'),
         ('drying', 'Séchage'),
         ('report', 'Rapport'),
         ('closed', 'Clôturé')],
        string='Étape', required=True, default='intake', index=True,
        tracking=True, copy=False)
    user_id = fields.Many2one(
        'res.users', string='Responsable', index=True, tracking=True,
        check_company=False,
        help='Optionnel à la création ; requis pour démarrer '
             'l\'évaluation.')
    assignment_alert_hours = fields.Integer(
        string='Délai d\'alerte d\'assignation (h)', required=True, default=24)
    notes = fields.Text(string='Notes')

    visit_ids = fields.One2many('restoration.visit', 'job_id', string='Visites')
    placement_ids = fields.One2many(
        'restoration.placement', 'job_id', string='Placements')
    line_ids = fields.One2many(
        'restoration.job.line', 'job_id', string='Lignes facturables')

    invoice_id = fields.Many2one(
        'account.move', string='Première facture', readonly=True, index=True,
        ondelete='restrict', copy=False)

    amount_pending = fields.Monetary(
        string='En attente HT', compute='_compute_amounts', store=True,
        readonly=True, currency_field='currency_id')
    amount_approved = fields.Monetary(
        string='Approuvé HT', compute='_compute_amounts', store=True,
        readonly=True, currency_field='currency_id')
    amount_invoiced = fields.Monetary(
        string='Facturé HT', compute='_compute_amounts', store=True,
        readonly=True, currency_field='currency_id')
    amount_total = fields.Monetary(
        string='Total HT', compute='_compute_amounts', store=True,
        readonly=True, currency_field='currency_id')
    amount_to_invoice = fields.Monetary(
        string='Reste à facturer HT', compute='_compute_amounts', store=True,
        readonly=True, currency_field='currency_id')

    visit_count = fields.Integer(
        string='Visites', compute='_compute_counts', store=True, readonly=True)
    placement_count = fields.Integer(
        string='Placements', compute='_compute_counts', store=True, readonly=True)
    active_placement_count = fields.Integer(
        string='Placements actifs', compute='_compute_counts', store=True,
        readonly=True)
    reading_count = fields.Integer(
        string='Relevés', compute='_compute_counts', store=True, readonly=True)
    last_reading_date = fields.Datetime(
        string='Dernier relevé le', compute='_compute_last_reading_date',
        store=True, readonly=True)

    is_unassigned_urgent = fields.Boolean(
        string='Urgence non assignée', compute='_compute_is_unassigned_urgent',
        search='_search_is_unassigned_urgent')

    invoice_ids = fields.Many2many(
        'account.move', string='Factures',
        compute='_compute_invoices', readonly=True,
        help='Affichage et bouton intelligent uniquement ; jamais en '
             'recherche.')
    invoice_count = fields.Integer(
        string='Factures', compute='_compute_invoices', readonly=True,
        help='Affichage et bouton intelligent uniquement ; jamais en '
             'recherche.')

    closed_date = fields.Datetime(
        string='Date de clôture', readonly=True, copy=False)
    report_generated = fields.Boolean(
        string='Rapport généré', required=True, default=False, readonly=True)

    _sql_constraints = [
        ('restoration_job_company_name_unique',
         'UNIQUE(company_id, name)',
         'Un autre dossier porte déjà cette référence dans cette société.'),
        ('restoration_job_assignment_alert_positive',
         'CHECK(assignment_alert_hours > 0)',
         'Le délai d\'alerte d\'assignation doit être supérieur à zéro.'),
    ]

    # ------------------------------------------------------------------
    # Creation: sequence + immutable company
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'restoration.job') or '/'
        return super().create(vals_list)

    def write(self, vals):
        # Stage transitions go through the workflow button methods
        # only (spec section 10.4); those methods set the internal
        # context flag below.  A direct write that would change the
        # stage (including kanban drag-and-drop) is refused.
        if vals.get('report_generated') \
                and not self.env.context.get('restoration_workflow'):
            for record in self:
                if not record.report_generated:
                    raise ValidationError(_(
                        'Le rapport ne peut être marqué comme généré que '
                        'par le bouton dédié, à l\'étape rapport.'))
        if 'stage' in vals \
                and not self.env.context.get('restoration_workflow'):
            for record in self:
                if record.stage != vals['stage']:
                    raise ValidationError(_(
                        'L\'étape d\'un dossier ne se change pas '
                        'directement : utilisez les boutons de workflow '
                        '(démarrer l\'évaluation, démarrer le travail, '
                        'démarrer le séchage, passer au rapport, '
                        'clôturer, rouvrir).'))
        if 'company_id' in vals:
            new_company = vals['company_id']
            new_company_id = new_company.id if hasattr(new_company, 'id') else new_company
            for record in self:
                if record.company_id.id != new_company_id:
                    raise ValidationError(_(
                        'La société d\'un dossier ne peut pas être '
                        'modifiée après création.'))
        return super().write(vals)

    def unlink(self):
        for job in self:
            if job.stage != 'intake':
                raise UserError(_(
                    'Seul un dossier en admission, sans visite, sans '
                    'placement, sans ligne et sans facture peut être '
                    'supprimé (dossier %(name)s, étape %(stage)s).',
                    name=job.name, stage=job.stage))
            if job.visit_ids or job.placement_ids or job.line_ids:
                raise UserError(_(
                    'Le dossier %(name)s a des visites, des placements '
                    'ou des lignes : il ne peut pas être supprimé.',
                    name=job.name))
            if job.invoice_id or job.invoice_ids:
                raise UserError(_(
                    'Le dossier %(name)s est lié à une facture : il ne '
                    'peut pas être supprimé.', name=job.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('assignment_alert_hours')
    def _check_assignment_alert_positive(self):
        for job in self:
            if (job.assignment_alert_hours or 0) <= 0:
                raise ValidationError(_(
                    'Le délai d\'alerte d\'assignation doit être '
                    'supérieur à zéro.'))

    @api.constrains('name', 'company_id')
    def _check_name_unique_per_company(self):
        for job in self:
            if not job.name or job.name == '/' or not job.company_id:
                continue
            duplicate = self.env['restoration.job'].search([
                ('company_id', '=', job.company_id.id),
                ('name', '=', job.name),
                ('id', '!=', job.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'Un autre dossier de cette société porte déjà la '
                    'référence %(name)s.', name=job.name))

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('line_ids.subtotal', 'line_ids.approval_state',
                 'line_ids.invoice_id')
    def _compute_amounts(self):
        for job in self:
            lines = job.line_ids
            job.amount_pending = sum(
                line.subtotal for line in lines
                if line.approval_state == 'pending')
            job.amount_approved = sum(
                line.subtotal for line in lines
                if line.approval_state == 'approved')
            job.amount_invoiced = sum(
                line.subtotal for line in lines if line.invoice_id)
            job.amount_total = sum(line.subtotal for line in lines)
            job.amount_to_invoice = job.amount_approved - job.amount_invoiced

    @api.depends('visit_ids', 'placement_ids', 'placement_ids.state',
                 'placement_ids.reading_count')
    def _compute_counts(self):
        for job in self:
            job.visit_count = len(job.visit_ids)
            job.placement_count = len(job.placement_ids)
            job.active_placement_count = len(job.placement_ids.filtered(
                lambda placement: placement.state == 'active'))
            job.reading_count = sum(
                placement.reading_count or 0 for placement in job.placement_ids)

    @api.depends('placement_ids.last_reading_date')
    def _compute_last_reading_date(self):
        for job in self:
            dates = job.placement_ids.mapped('last_reading_date')
            dates = [date for date in dates if date]
            job.last_reading_date = max(dates) if dates else False

    @api.depends('urgency', 'user_id', 'stage')
    def _compute_is_unassigned_urgent(self):
        for job in self:
            job.is_unassigned_urgent = bool(
                job.urgency in ('high', 'emergency')
                and not job.user_id
                and job.stage != 'closed')

    def _search_is_unassigned_urgent(self, operator, value):
        # Direct domain translation: a nested self.search() here
        # returns nothing on Odoo 19+ (searches during search
        # compilation are short-circuited by the new ORM).
        # Odoo 19 also normalizes ('flag', '=', True) to
        # ('flag', 'in', [True]) before calling this method, so
        # 'in'/'not in' must be handled too (harmless on 18).
        wanted = _flag_search_wanted(operator, value)
        if wanted is None or wanted == 'none':
            return [('id', 'in', [])]
        if wanted == 'all':
            return []
        if wanted:
            return [
                ('urgency', 'in', ('high', 'emergency')),
                ('user_id', '=', False),
                ('stage', '!=', 'closed'),
            ]
        # Negation of the AND above: OR of the negated leaves.
        return ['|', ('urgency', 'not in', ('high', 'emergency')),
                '|', ('user_id', '!=', False), ('stage', '=', 'closed')]

    @api.depends('line_ids.invoice_id')
    def _compute_invoices(self):
        for job in self:
            invoice_ids = sorted(set(job.line_ids.mapped('invoice_id').ids))
            if job.invoice_id and job.invoice_id.id not in invoice_ids:
                invoice_ids = sorted(invoice_ids + [job.invoice_id.id])
            job.invoice_ids = self.env['account.move'].browse(invoice_ids)
            job.invoice_count = len(invoice_ids)

    # ------------------------------------------------------------------
    # Workflow buttons (every gate re-checked server-side)
    # ------------------------------------------------------------------
    def _check_stage(self, allowed, action_label):
        if self.stage not in allowed:
            raise UserError(_(
                '%(action)s n\'est possible qu\'à l\'étape %(allowed)s '
                '(étape actuelle : %(stage)s).',
                action=action_label,
                allowed=' / '.join(allowed),
                stage=self.stage))

    def action_assign_to_me(self):
        if not (_is_restoration_user(self.env) or _is_manager(self.env)):
            raise AccessError(_(
                'Seul un utilisateur restauration peut s\'assigner un dossier.'))
        for job in self:
            if job.stage == 'closed':
                raise UserError(_(
                    'Un dossier clôturé ne peut pas être réassigné. '
                    'Rouvrez-le d\'abord (manager).'))
            job.write({'user_id': self.env.user.id})
        return True

    def action_start_assessment(self):
        for job in self:
            job._check_stage(('intake',), _('Démarrer l\'évaluation'))
            if not job.partner_id:
                raise UserError(_(
                    'Renseignez le client du dossier avant de passer à '
                    'l\'évaluation.'))
            if not job.incident_type:
                raise UserError(_(
                    'Renseignez le type d\'incident avant de passer à '
                    'l\'évaluation.'))
            if not job.user_id:
                raise UserError(_(
                    'Assignez un responsable au dossier avant de passer '
                    'à l\'évaluation.'))
            job.with_context(restoration_workflow=True).write(
                {'stage': 'assessment'})
        return True

    def action_start_work(self):
        for job in self:
            job._check_stage(('assessment',), _('Démarrer le travail'))
            if job.visit_count < 1:
                raise UserError(_(
                    'Au moins une visite est requise : enregistrez une '
                    'visite d\'évaluation avant de démarrer le travail.'))
            job.with_context(restoration_workflow=True).write(
                {'stage': 'in_progress'})
        return True

    def action_start_drying(self):
        for job in self:
            job._check_stage(('in_progress',), _('Démarrer le séchage'))
            if job.active_placement_count < 1:
                raise UserError(_(
                    'Au moins un équipement doit être en place : posez '
                    'un placement actif avant de démarrer le séchage.'))
            job.with_context(restoration_workflow=True).write(
                {'stage': 'drying'})
        return True

    def action_go_to_report(self):
        for job in self:
            job._check_stage(
                ('in_progress', 'drying'), _('Passer au rapport'))
            if job.active_placement_count:
                if job.stage == 'in_progress':
                    raise UserError(_(
                        '%(count)s placement(s) encore actif(s) : démarrez '
                        'le séchage et reprenez le matériel avant le '
                        'rapport.',
                        count=job.active_placement_count))
                raise UserError(_(
                    '%(count)s placement(s) encore actif(s) : reprenez '
                    'tout le matériel avant le rapport.',
                    count=job.active_placement_count))
            for placement in job.placement_ids:
                if (placement.reading_count or 0) < 1:
                    raise UserError(_(
                        'Le placement %(name)s n\'a aucun relevé daté : '
                        'saisissez au moins un relevé avant le rapport.',
                        name=placement.name or placement.id))
            job.with_context(restoration_workflow=True).write(
                {'stage': 'report'})
        return True

    def action_mark_report_generated(self):
        for job in self:
            job._check_stage(('report',), _('Marquer le rapport généré'))
            job.with_context(restoration_workflow=True).write(
                {'report_generated': True})
        return True

    def action_close_job(self):
        for job in self:
            job._check_stage(('report',), _('Clôturer'))
            if job.active_placement_count:
                raise UserError(_(
                    'Clôture impossible : %(count)s placement(s) '
                    'actif(s) sur ce dossier. Reprenez tout le matériel '
                    'avant de clôturer.',
                    count=job.active_placement_count))
            if not job.report_generated:
                raise UserError(_(
                    'Clôture impossible : le rapport de fin de chantier '
                    'n\'a pas été marqué comme généré.'))
            if not job.line_ids.filtered(
                    lambda line: line.approval_state == 'approved'):
                raise UserError(_(
                    'Clôture impossible : au moins une ligne approuvée '
                    'est requise. Faites approuver une ligne par un '
                    'manager.'))
            job.with_context(restoration_workflow=True).write({
                'stage': 'closed',
                'closed_date': fields.Datetime.now(),
            })
        return True

    def action_reopen_job(self):
        if not _is_manager(self.env):
            raise AccessError(_(
                'Seul un manager restauration peut rouvrir un dossier '
                'clôturé.'))
        for job in self:
            job._check_stage(('closed',), _('Rouvrir'))
            job.with_context(restoration_workflow=True).write({
                'stage': 'report',
                'closed_date': False,
                'report_generated': False,
            })
        return True

    # ------------------------------------------------------------------
    # Placement entry point + smart buttons
    # ------------------------------------------------------------------
    def action_new_placement(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Nouveau placement'),
            'res_model': 'restoration.placement',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
            'context': {
                'default_job_id': self.id,
                'default_company_id': self.company_id.id,
            },
        }

    def _open_action(self, res_model, domain, name):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': res_model,
            'view_mode': 'list,form',
            'domain': domain,
            'context': {'default_job_id': self.id} if res_model != 'account.move' else {},
            'target': 'current',
        }

    def action_open_visits(self):
        return self._open_action(
            'restoration.visit', [('job_id', '=', self.id)], _('Visites'))

    def action_open_placements(self):
        return self._open_action(
            'restoration.placement', [('job_id', '=', self.id)], _('Placements'))

    def action_open_readings(self):
        return self._open_action(
            'restoration.reading', [('job_id', '=', self.id)], _('Relevés'))

    def action_open_lines(self):
        return self._open_action(
            'restoration.job.line', [('job_id', '=', self.id)],
            _('Lignes facturables'))

    def action_open_invoices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Factures'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
            'target': 'current',
        }

    def action_open_invoice(self):
        self.ensure_one()
        if self.invoice_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Facture'),
                'res_model': 'account.move',
                'res_id': self.invoice_id.id,
                'view_mode': 'form',
                'views': [(False, 'form')],
                'target': 'current',
            }
        return self.action_open_invoices()

    # ------------------------------------------------------------------
    # Invoice generation: one draft, approved uninvoiced lines only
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
                # Odoo 18: the category income account field is named
                # property_account_income_categ_id (company dependent).
                account = getattr(
                    category.with_company(self.company_id),
                    'property_account_income_categ_id', False) or getattr(
                    category.with_company(self.company_id),
                    'property_account_income_id', False)
                if account:
                    return account
        # Odoo 17+: account.account links companies via company_ids (m2m),
        # there is no company_id field anymore.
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
                '%(company)s : configurez un compte de produits/revenus '
                'avant de générer la facture.',
                company=self.company_id.name))
        return income_accounts.sorted(key=lambda acc: (acc.code or '', acc.id))[:1]

    def action_create_invoice(self):
        created_moves = self.env['account.move']
        for job in self:
            eligible = job.line_ids.filtered(
                lambda line: line.approval_state == 'approved'
                and not line.invoice_id).sorted(key=lambda line: line.id)
            if not eligible:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Facturation'),
                        'message': _(
                            'Aucune ligne approuvée non facturée à facturer.'),
                        'type': 'warning',
                        'sticky': False,
                    },
                }
            journal = self.env['account.journal'].search([
                ('type', '=', 'sale'),
                ('company_id', '=', job.company_id.id),
                ('active', '=', True),
            ], limit=1)
            if not journal:
                raise UserError(_(
                    'Aucun journal de vente actif pour la société '
                    '%(company)s : créez-en un avant de facturer.',
                    company=job.company_id.name))
            # Resolve every account BEFORE creating the move, so a
            # missing income account never leaves an orphan move.
            line_vals_list = []
            for line in eligible:
                account = job._get_invoice_account(line)
                line_vals_list.append({
                    'product_id': line.product_id.id or False,
                    'name': line.name,
                    'quantity': line.quantity,
                    'price_unit': line.unit_price,
                    'account_id': account.id,
                    'tax_ids': [Command.clear()],
                })
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': (job.payer_partner_id or job.partner_id).id,
                'company_id': job.company_id.id,
                'currency_id': job.currency_id.id,
                'journal_id': journal.id,
                'invoice_date': fields.Date.context_today(job),
                'invoice_origin': job.name,
                'invoice_line_ids': [
                    Command.create(vals) for vals in line_vals_list],
            })
            created_moves |= move
            eligible.with_context(
                restoration_from_invoice=True).write({'invoice_id': move.id})
            if not job.invoice_id:
                job.write({'invoice_id': move.id})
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
    # Cron: unassigned urgent jobs (spec section 13.2)
    # ------------------------------------------------------------------
    def _restoration_open_activity_domain(self, res_model, res_id, summary):
        activity = self.env['mail.activity']
        domain = [
            ('res_model', '=', res_model),
            ('res_id', '=', res_id),
            ('summary', '=', summary),
        ]
        if 'date_done' in activity._fields:
            domain.append(('date_done', '=', False))
        elif 'done_date' in activity._fields:
            domain.append(('done_date', '=', False))
        if 'active' in activity._fields:
            domain.append(('active', '=', True))
        return domain

    @api.model
    def _first_manager_for_company(self, company):
        manager_users = self.env['res.users'].search([
            ('active', '=', True),
        ]).filtered(
            lambda user: _user_is_manager(user))
        for user in manager_users:
            allowed = user.company_ids
            if company and company.id in allowed.ids:
                return user
        return manager_users[:1]

    @api.model
    def cron_alert_unassigned_urgent_jobs(self):
        now = fields.Datetime.now()
        candidates = self.search([
            ('stage', '!=', 'closed'),
            ('urgency', 'in', ('high', 'emergency')),
            ('user_id', '=', False),
        ])
        for job in candidates:
            created = job.create_date
            if not created:
                continue
            deadline = created + timedelta(
                hours=job.assignment_alert_hours or 24)
            if deadline > now:
                continue
            activity = self.env['mail.activity']
            summary = _('Urgence non assignée')
            domain = self._restoration_open_activity_domain(
                'restoration.job', job.id, summary)
            if activity.search(domain, limit=1):
                continue
            assignee = self._first_manager_for_company(job.company_id) \
                or job.create_uid or self.env.user
            activity_type = self.env.ref(
                'mail.mail_activity_data_todo', raise_if_not_found=False)
            note = _(
                '<p>Dossier %(name)s en urgence « %(urgency)s » non '
                'assigné depuis le %(created)s. Assignez un responsable.</p>',
                name=job.name,
                urgency=job.urgency,
                created=created)
            vals = {
                'summary': summary,
                'note': note,
                'date_deadline': fields.Date.context_today(self),
                'user_id': assignee.id if assignee else False,
                'res_id': job.id,
            }
            if activity_type:
                vals['activity_type_id'] = activity_type.id
            if 'res_model_id' in activity._fields:
                vals['res_model_id'] = self.env['ir.model']._get_id(
                    'restoration.job')
            elif 'res_model' in activity._fields:
                vals['res_model'] = 'restoration.job'
            activity.create(vals)
        return True

    # ------------------------------------------------------------------
    # Dashboard (spec section 14.2): exactly seven keys, current company
    # ------------------------------------------------------------------
    @api.model
    def get_dashboard_data(self):
        company = self.env.company
        jobs = self.search([('company_id', '=', company.id)])
        billable_jobs = jobs.filtered(
            lambda job: (job.amount_to_invoice or 0) > 0)
        return {
            'unassigned_urgent_count': self.search_count([
                ('company_id', '=', company.id),
                ('is_unassigned_urgent', '=', True),
            ]),
            'reading_overdue_count': self.env['restoration.placement'].search_count([
                ('company_id', '=', company.id),
                ('reading_overdue', '=', True),
            ]),
            'deployed_equipment_count': self.env['restoration.equipment'].search_count([
                ('company_id', '=', company.id),
                ('state', '=', 'deployed'),
            ]),
            'approved_unbilled_amount': round(
                sum(job.amount_to_invoice or 0.0 for job in billable_jobs), 2),
            'currency_code': company.currency_id.name or '',
            'approved_unbilled_job_count': len(billable_jobs),
            'awaiting_report_count': self.search_count([
                ('company_id', '=', company.id),
                ('stage', '=', 'report'),
            ]),
        }


def _user_is_manager(user):
    """Manager check on an arbitrary user record (cron assignee search)."""
    try:
        return user.has_group(
            'damage_restoration_manager.group_restoration_manager')
    except Exception:  # pragma: no cover
        return False

# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Deployment states that reserve their cases ("réservant"): a case may
# appear on at most one deployment in one of these states per company.
# Keep in sync with exhibition_deployment.RESERVING_STATES.
RESERVING_STATES = (
    'packed', 'in_transit_out', 'assembling', 'assembled', 'live',
    'dismantling', 'returned_check',
)


def _ref_id(value):
    """Extract a record id from a create() value (int or x2many tuple)."""
    if not value:
        return False
    if isinstance(value, (list, tuple)):
        return value[1] if len(value) > 1 else False
    return getattr(value, 'id', value)


class ExhibitionPackingCase(models.Model):
    _name = 'exhibition.packing.case'
    _description = 'Caisse de transport'
    _order = 'case_code, id'
    _rec_name = 'case_code'

    stand_id = fields.Many2one(
        'exhibition.stand', string='Stand', required=True, index=True,
        ondelete='cascade', check_company=True)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')
    case_code = fields.Char(
        string='Code caisse', required=True, copy=False,
        help='Étiquette réelle de la caisse ; séquence EC#### si vide.')
    label = fields.Char(string='Libellé')
    is_sealed = fields.Boolean(string='Scellée', default=False)
    seal_number = fields.Char(
        string='N° de scellé',
        help='Conservé à l\'ouverture, comme trace.')
    sealed_at = fields.Datetime(string='Scellée le', readonly=True)
    packing_line_ids = fields.One2many(
        'exhibition.packing.line', 'case_id', string='Contenu')
    total_items = fields.Integer(
        string='Articles', compute='_compute_total_items', store=True,
        readonly=True)
    deployment_ids = fields.Many2many(
        'exhibition.deployment', string='Déploiements',
        relation='exhibition_deployment_packing_case_rel',
        column1='packing_case_id', column2='deployment_id')
    case_state = fields.Selection(
        [('at_workshop', 'Atelier'),
         ('in_transit', 'En transit'),
         ('at_show', 'Sur salon'),
         ('returned_check', 'Contrôle retour')],
        string='État', compute='_compute_case_state', store=True,
        readonly=True)
    active = fields.Boolean(string='Active', default=True)

    _sql_constraints = [
        ('exhibition_packing_case_code_company_unique',
         'UNIQUE(case_code, company_id)',
         'Une autre caisse porte déjà ce code dans cette société.'),
    ]

    # ------------------------------------------------------------------
    # Creation: sequence code assigned BEFORE the duplicate guard
    # (both intra-batch and against existing rows), plus company
    # inheritance from the stand when not supplied.  The SQL UNIQUE
    # fires at INSERT, so duplicates are raised here as
    # ValidationError instead of a raw IntegrityError.
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        seen = set()
        for vals in vals_list:
            if not vals.get('case_code'):
                vals['case_code'] = self.env['ir.sequence'].next_by_code(
                    'exhibition.packing.case') or '/'
            stand_id = _ref_id(vals.get('stand_id'))
            if stand_id and not vals.get('company_id'):
                stand = self.env['exhibition.stand'].browse(stand_id)
                if stand.exists():
                    vals['company_id'] = stand.company_id.id
            company_id = _ref_id(vals.get('company_id')) \
                or self.env.company.id
            key = (vals['case_code'], company_id)
            if key in seen:
                raise ValidationError(_(
                    'Code caisse « %(code)s » en double dans le lot pour '
                    'cette société.', code=vals['case_code']))
            seen.add(key)
            # sudo(): existence check only, on caller-supplied values
            # (see exhibition.stand.create for the rationale).
            existing = self.sudo().search([
                ('case_code', '=', vals['case_code']),
                ('company_id', '=', company_id),
            ], limit=1)
            if existing:
                raise ValidationError(_(
                    'Une autre caisse porte déjà le code « %(code)s » '
                    'dans cette société.', code=vals['case_code']))
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        # The stand of a case holding packing lines is immutable.  This
        # is enforced in write() (not @api.constrains): creating a case
        # together with its lines in one nested create must stay legal,
        # only a later change of stand is refused.
        if 'stand_id' in vals:
            new_stand_id = _ref_id(vals['stand_id'])
            for case in self:
                if case.stand_id.id != new_stand_id \
                        and case.packing_line_ids:
                    raise ValidationError(_(
                        'Le stand de la caisse « %(code)s » ne peut pas '
                        'être modifié : la caisse contient déjà des '
                        'lignes de colisage.', code=case.case_code))
        # Server-side sealing timestamps (never an onchange).
        if 'is_sealed' in vals:
            if vals['is_sealed']:
                if 'sealed_at' not in vals \
                        and self.filtered(lambda case: not case.is_sealed):
                    vals['sealed_at'] = fields.Datetime.now()
            elif 'sealed_at' not in vals:
                vals['sealed_at'] = False
        return super().write(vals)

    def unlink(self):
        for case in self:
            reserving = case.deployment_ids.filtered(
                lambda deployment: deployment.state in RESERVING_STATES)
            if reserving:
                raise ValidationError(_(
                    'La caisse « %(code)s » est utilisée par un '
                    'déploiement en cours (%(name)s) : elle ne peut pas '
                    'être supprimée.',
                    code=case.case_code,
                    name=reserving[0].display_name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('company_id', 'stand_id')
    def _check_company_matches_stand(self):
        for case in self:
            if case.company_id and case.stand_id \
                    and case.company_id != case.stand_id.company_id:
                raise ValidationError(_(
                    'La société de la caisse « %(code)s » doit être '
                    'celle du stand.', code=case.case_code))

    # ------------------------------------------------------------------
    # Seal / unseal actions
    # ------------------------------------------------------------------
    def action_seal(self):
        self.write({'is_sealed': True})
        return True

    def action_unseal(self):
        for case in self:
            reserving = case.deployment_ids.filtered(
                lambda deployment: deployment.state in RESERVING_STATES)
            if reserving:
                raise ValidationError(_(
                    'La caisse « %(code)s » ne peut pas être descellée '
                    'pendant le déploiement en cours (%(name)s). '
                    'Repasser le déploiement en brouillon d\'abord.',
                    code=case.case_code,
                    name=reserving[0].display_name))
        # seal_number is deliberately kept as a trace.
        self.write({'is_sealed': False})
        return True

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('packing_line_ids.quantity')
    def _compute_total_items(self):
        for case in self:
            case.total_items = sum(
                line.quantity or 0 for line in case.packing_line_ids)

    @api.depends('deployment_ids.state', 'deployment_ids.case_ids')
    def _compute_case_state(self):
        for case in self:
            states = set(case.deployment_ids.mapped('state'))
            if states & {'assembling', 'assembled', 'live', 'dismantling'}:
                case.case_state = 'at_show'
            elif 'in_transit_out' in states:
                case.case_state = 'in_transit'
            elif 'returned_check' in states:
                case.case_state = 'returned_check'
            else:
                case.case_state = 'at_workshop'

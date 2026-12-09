# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def _ref_id(value):
    """Extract a record id from a create() value (int or x2many tuple)."""
    if not value:
        return False
    if isinstance(value, (list, tuple)):
        return value[1] if len(value) > 1 else False
    return getattr(value, 'id', value)


class ExhibitionStand(models.Model):
    _name = 'exhibition.stand'
    _description = 'Stand réutilisable'
    _order = 'code, id'
    _rec_name = 'name'

    partner_id = fields.Many2one(
        'res.partner', string='Client propriétaire', required=True,
        index=True, ondelete='restrict', check_company=False,
        help='Client propriétaire du stand, partenaire facturé des services.')
    name = fields.Char(string='Désignation', required=True)
    code = fields.Char(string='Code', required=True, copy=False)
    width_m = fields.Float(
        string='Largeur (m)', required=True, default=0.0, digits=(16, 2))
    depth_m = fields.Float(
        string='Profondeur (m)', required=True, default=0.0, digits=(16, 2))
    height_m = fields.Float(
        string='Hauteur (m)', required=True, default=0.0, digits=(16, 2))
    surface_sqm = fields.Float(
        string='Surface (m²)', compute='_compute_surface_sqm', store=True,
        digits=(16, 2), readonly=True)
    storage_location = fields.Char(string='Lieu de stockage')
    condition_notes = fields.Text(string='État général')
    element_ids = fields.One2many(
        'exhibition.stand.element', 'stand_id', string='Éléments')
    case_ids = fields.One2many(
        'exhibition.packing.case', 'stand_id', string='Caisses')
    deployment_ids = fields.One2many(
        'exhibition.deployment', 'stand_id', string='Déploiements')
    element_count = fields.Integer(
        string='Éléments', compute='_compute_counts', store=True, readonly=True)
    case_count = fields.Integer(
        string='Caisses', compute='_compute_counts', store=True, readonly=True)
    stand_state = fields.Selection(
        [('at_workshop', 'Atelier'),
         ('in_transit', 'En transit'),
         ('at_show', 'Sur salon'),
         ('returned_check', 'Contrôle retour')],
        string='État', compute='_compute_stand_state', store=True,
        readonly=True)
    active = fields.Boolean(string='Actif', default=True)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')

    _sql_constraints = [
        ('exhibition_stand_code_company_unique',
         'UNIQUE(code, company_id)',
         'Un autre stand porte déjà ce code dans cette société.'),
    ]

    # ------------------------------------------------------------------
    # Creation: sequence code + pre-creation duplicate guard.  The SQL
    # UNIQUE constraint fires at INSERT, before @api.constrains ever
    # runs, so duplicates are rejected here with a clean
    # ValidationError (intra-batch and against the database).
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        seen = set()
        for vals in vals_list:
            if not vals.get('code'):
                vals['code'] = self.env['ir.sequence'].next_by_code(
                    'exhibition.stand') or '/'
            company_id = _ref_id(vals.get('company_id')) \
                or self.env.company.id
            key = (vals['code'], company_id)
            if key in seen:
                raise ValidationError(_(
                    'Code stand « %(code)s » en double dans le lot pour '
                    'cette société.', code=vals['code']))
            seen.add(key)
            # sudo(): existence check only, on values supplied by the
            # caller; a company the creator cannot see must still block
            # the INSERT with a ValidationError instead of a raw SQL
            # IntegrityError.  No record data is read back.
            existing = self.sudo().search([
                ('code', '=', vals['code']),
                ('company_id', '=', company_id),
            ], limit=1)
            if existing:
                raise ValidationError(_(
                    'Un autre stand porte déjà le code « %(code)s » dans '
                    'cette société.', code=vals['code']))
        return super().create(vals_list)

    def unlink(self):
        # Access rights first: a user without unlink permission must
        # get AccessError, not the business guard below.
        # check_access_rule() is deprecated since 18.0; check_access
        # covers rights+rules on 18/19/20.
        _check = getattr(self, 'check_access', None)
        if _check:
            _check('unlink')
        else:  # pragma: no cover - older versions fallback
            self.check_access_rights('unlink')
            self.check_access_rule('unlink')
        for stand in self:
            if stand.deployment_ids:
                raise ValidationError(_(
                    'Le stand « %(name)s » a des déploiements : il ne '
                    'peut pas être supprimé.', name=stand.name))
        return super().unlink()

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('width_m', 'depth_m', 'height_m')
    def _check_dimensions_positive(self):
        for stand in self:
            if (stand.width_m or 0) <= 0 or (stand.depth_m or 0) <= 0 \
                    or (stand.height_m or 0) <= 0:
                raise ValidationError(_(
                    'Largeur, profondeur et hauteur du stand doivent '
                    'être supérieures à zéro.'))

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('width_m', 'depth_m')
    def _compute_surface_sqm(self):
        for stand in self:
            stand.surface_sqm = (stand.width_m or 0.0) * (stand.depth_m or 0.0)

    @api.depends('element_ids', 'case_ids')
    def _compute_counts(self):
        for stand in self:
            stand.element_count = len(stand.element_ids)
            stand.case_count = len(stand.case_ids)

    @api.depends('deployment_ids.state')
    def _compute_stand_state(self):
        for stand in self:
            states = set(stand.deployment_ids.mapped('state'))
            if states & {'assembling', 'assembled', 'live', 'dismantling'}:
                stand.stand_state = 'at_show'
            elif 'in_transit_out' in states:
                stand.stand_state = 'in_transit'
            elif 'returned_check' in states:
                stand.stand_state = 'returned_check'
            else:
                stand.stand_state = 'at_workshop'

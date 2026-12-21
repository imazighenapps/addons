# -*- coding: utf-8 -*-
"""Plans d'installation par propriété — ``hl.install_plan`` / ``hl.install_plan.line``.

Le plan est ancré à la propriété (il survit aux saisons) ; le contrat le
référence en option. La validation est réservée au manager (garde
interne, l'ACL laissant le technicien écrire le plan).
"""

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .hl_utils import (
    assign_sequences,
    check_access_guard,
    check_code_uniqueness,
    inherit_company_id,
)

MANAGER_GROUP = 'holiday_lighting_manager.group_holiday_lighting_manager'


class HlInstallPlan(models.Model):
    _name = 'hl.install_plan'
    _description = "Plan d'installation par propriété"
    _order = 'code, id'
    _rec_name = 'name'

    name = fields.Char(required=True)
    code = fields.Char(required=True, default=False)
    property_id = fields.Many2one(
        'hl.property', required=True, ondelete='restrict', index=True,
        check_company=True, string='Propriété')
    partner_id = fields.Many2one(
        'res.partner', related='property_id.partner_id', store=True,
        readonly=True, string='Client')
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        index=True, ondelete='restrict')
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('validated', 'Validé par le client'),
        ('archived', 'Archivé'),
    ], required=True, default='draft', string='État')
    line_ids = fields.One2many(
        'hl.install_plan.line', 'plan_id', string='Lignes du plan')
    total_lines = fields.Integer(
        compute='_compute_total_lines', store=True, string='Lignes')
    is_default = fields.Boolean(
        compute='_compute_is_default', store=True, string='Plan par défaut')
    contract_ids = fields.One2many(
        'hl.contract', 'install_plan_id', string='Contrats')
    validated_by_name = fields.Char(string='Validé par (client)')
    validated_at = fields.Datetime(string='Validé le')
    validated_by_user_id = fields.Many2one(
        'res.users', ondelete='set null', string='Validation enregistrée par')
    attachment_ids = fields.Many2many(
        'ir.attachment', relation='hl_install_plan_attachment_rel',
        string='Photos modèle')
    notes = fields.Text()
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('hl_install_plan_code_company_unique',
         'UNIQUE(code, company_id)',
         'Le code de plan existe déjà pour cette société.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        assign_sequences(self.env, vals_list, 'code', 'hl.install_plan')
        check_code_uniqueness(self.env, 'hl.install_plan', 'code', vals_list)
        return super().create(vals_list)

    @api.depends('line_ids')
    def _compute_total_lines(self):
        for record in self:
            record.total_lines = len(record.line_ids)

    @api.depends('property_id.default_install_plan_id')
    def _compute_is_default(self):
        for record in self:
            default_plan = record.property_id.default_install_plan_id
            record.is_default = bool(default_plan and default_plan.id == record.id)

    def _check_manager(self):
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(_(
                'Cette action est réservée au groupe '
                '« Décorations lumineuses — Manager ».'))

    def _remove_from_property_default(self):
        self.ensure_one()
        if self.property_id.default_install_plan_id.id == self.id:
            self.property_id.write({'default_install_plan_id': False})

    def action_validate(self):
        self._check_manager()
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_(
                'Seul un plan brouillon peut être validé.'))
        if not self.line_ids:
            raise ValidationError(_(
                'Ajoutez au moins une ligne au plan avant de le valider '
                'avec le client.'))
        if not (self.validated_by_name or '').strip():
            raise ValidationError(_(
                'Indiquez le nom du client qui valide le plan avant '
                'validation.'))
        self.write({
            'state': 'validated',
            'validated_at': fields.Datetime.now(),
            'validated_by_user_id': self.env.user.id,
        })
        if not self.property_id.default_install_plan_id:
            self.property_id.write({'default_install_plan_id': self.id})
        return True

    def action_reopen(self):
        self._check_manager()
        self.ensure_one()
        if self.state != 'validated':
            raise UserError(_(
                'Seul un plan validé peut être rouvert en brouillon.'))
        self.write({
            'state': 'draft',
            'validated_by_name': False,
            'validated_at': False,
            'validated_by_user_id': False,
        })
        self._remove_from_property_default()
        return True

    def action_archive(self):
        self._check_manager()
        self.ensure_one()
        if self.state == 'archived':
            raise UserError(_('Ce plan est déjà archivé.'))
        self.write({'state': 'archived'})
        self._remove_from_property_default()
        return True

    def action_set_as_property_default(self):
        self._check_manager()
        self.ensure_one()
        if self.state == 'archived':
            raise UserError(_(
                'Un plan archivé ne peut pas devenir le plan par défaut '
                'de la propriété.'))
        self.property_id.write({'default_install_plan_id': self.id})
        return True


class HlInstallPlanLine(models.Model):
    _name = 'hl.install_plan.line'
    _description = 'Ligne de plan par zone'
    _order = 'sequence, id'

    plan_id = fields.Many2one(
        'hl.install_plan', required=True, ondelete='cascade', index=True,
        check_company=True, string='Plan')
    company_id = fields.Many2one(
        'res.company', ondelete='restrict', index=True, string='Société')
    sequence = fields.Integer(default=10)
    zone_id = fields.Many2one(
        'hl.property.zone', ondelete='set null', string='Zone',
        check_company=True)
    zone_label = fields.Char(string='Zone (repli libre)')
    property_id = fields.Many2one(
        'hl.property', related='plan_id.property_id', string='Propriété')
    description = fields.Char(required=True)
    quantity_estimated = fields.Float(
        required=True, digits=(16, 2), default=0.0,
        string='Quantité estimée')
    unit = fields.Selection([
        ('meter', 'm'),
        ('piece', 'Pièce'),
        ('set', 'Jeu'),
    ], required=True, default='meter', string='Unité')
    color = fields.Char(string='Couleur')
    notes = fields.Text()
    attachment_ids = fields.Many2many(
        'ir.attachment', relation='hl_install_plan_line_attachment_rel',
        string='Photo modèle')

    _sql_constraints = [
        ('hl_install_plan_line_quantity_positive',
         'CHECK(quantity_estimated > 0)',
         'La quantité estimée d’une ligne de plan doit être '
         'supérieure à zéro.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(self.env, vals_list, 'plan_id', 'hl.install_plan')
        plan_ids = {vals['plan_id'] for vals in vals_list if vals.get('plan_id')}
        zone_ids = {vals['zone_id'] for vals in vals_list if vals.get('zone_id')}
        plans = self.env['hl.install_plan'].browse(sorted(plan_ids))
        zones = self.env['hl.property.zone'].browse(sorted(zone_ids))
        plan_property = {plan.id: plan.property_id.id for plan in plans}
        zone_property = {zone.id: zone.property_id.id for zone in zones}
        for vals in vals_list:
            if (vals.get('quantity_estimated') or 0) <= 0:
                raise ValidationError(_(
                    'La quantité estimée d’une ligne de plan doit être '
                    'supérieure à zéro.'))
            if not vals.get('zone_id') and not (
                    vals.get('zone_label') or '').strip():
                raise ValidationError(_(
                    'Choisissez une zone de référence ou saisissez un '
                    'libellé de zone libre.'))
            if vals.get('zone_id') and vals.get('plan_id'):
                if zone_property.get(vals['zone_id']) != plan_property.get(
                        vals['plan_id']):
                    raise ValidationError(_(
                        'La zone de la ligne n’appartient pas à la '
                        'propriété du plan.'))
        return super().create(vals_list)

    @api.constrains('zone_id', 'zone_label', 'plan_id', 'quantity_estimated')
    def _check_line_consistency(self):
        for record in self:
            if (record.quantity_estimated or 0) <= 0:
                raise ValidationError(_(
                    'La quantité estimée d’une ligne de plan doit être '
                    'supérieure à zéro.'))
            if not record.zone_id and not (record.zone_label or '').strip():
                raise ValidationError(_(
                    'Choisissez une zone de référence ou saisissez un '
                    'libellé de zone libre.'))
            if record.zone_id and record.plan_id:
                if record.zone_id.property_id.id != record.plan_id.property_id.id:
                    raise ValidationError(_(
                        'La zone de la ligne n’appartient pas à la '
                        'propriété du plan.'))

    def _check_plan_draft(self):
        for record in self:
            if record.plan_id.state != 'draft':
                raise ValidationError(_(
                    'Les lignes d’un plan « %(state)s » sont verrouillées : '
                    'rouvrez le plan en brouillon pour les modifier.',
                    state=record.plan_id.state))

    def write(self, vals):
        check_access_guard(self, 'write')
        self._check_plan_draft()
        return super().write(vals)

    def unlink(self):
        check_access_guard(self, 'unlink')
        self._check_plan_draft()
        return super().unlink()

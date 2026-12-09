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


class ExhibitionDeploymentDamageLine(models.Model):
    _name = 'exhibition.deployment.damage.line'
    _description = 'Avarie constatée au retour'
    _order = 'id'
    _check_company_auto = True

    deployment_id = fields.Many2one(
        'exhibition.deployment', string='Déploiement', required=True,
        index=True, ondelete='cascade', check_company=True)
    # Direct company field, NOT required / NOT related: inherited from
    # the deployment in create() (house standard for child lines).
    company_id = fields.Many2one(
        'res.company', string='Société', required=False, index=True,
        ondelete='restrict')
    element_id = fields.Many2one(
        'exhibition.stand.element', string='Élément concerné',
        ondelete='restrict', check_company=False)
    description = fields.Text(string='Constat', required=True)
    attachment_ids = fields.Many2many(
        'ir.attachment', string='Photos jointes',
        relation='exhibition_damage_attachment_rel',
        column1='damage_line_id', column2='attachment_id')
    repair_cost = fields.Monetary(
        string='Coût de réparation', default=0.0,
        currency_field='currency_id')
    is_treated = fields.Boolean(string='Traitée', default=False)
    treated_by_id = fields.Many2one(
        'res.users', string='Traitée par', readonly=True,
        ondelete='set null', check_company=False)
    treated_at = fields.Datetime(string='Traitée le', readonly=True)
    currency_id = fields.Many2one(
        'res.currency', string='Devise',
        related='company_id.currency_id', store=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            deployment_id = _ref_id(vals.get('deployment_id'))
            if deployment_id and not vals.get('company_id'):
                deployment = self.env['exhibition.deployment'] \
                    .browse(deployment_id)
                if deployment.exists():
                    vals['company_id'] = deployment.company_id.id
            if vals.get('is_treated'):
                vals.setdefault('treated_by_id', self.env.user.id)
                vals.setdefault('treated_at', fields.Datetime.now())
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        # Server-side treatment stamp, set/cleared here (never onchange).
        if 'is_treated' in vals:
            if vals['is_treated']:
                vals.setdefault('treated_by_id', self.env.user.id)
                vals.setdefault('treated_at', fields.Datetime.now())
            else:
                vals.setdefault('treated_by_id', False)
                vals.setdefault('treated_at', False)
        return super().write(vals)

    @api.constrains('repair_cost')
    def _check_repair_cost_non_negative(self):
        for line in self:
            if (line.repair_cost or 0) < 0:
                raise ValidationError(_(
                    'Le coût de réparation ne peut pas être négatif.'))

    @api.constrains('element_id', 'deployment_id')
    def _check_element_belongs_to_deployment_stand(self):
        for line in self:
            if line.element_id and line.deployment_id \
                    and line.element_id.stand_id \
                    != line.deployment_id.stand_id:
                raise ValidationError(_(
                    'L\'élément « %(element)s » n\'appartient pas au '
                    'stand du déploiement.',
                    element=line.element_id.name))

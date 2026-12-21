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


class ExhibitionDeploymentChecklistLine(models.Model):
    _name = 'exhibition.deployment.checklist.line'
    _description = 'Étape de checklist de déploiement'
    _order = 'sequence, id'
    _check_company_auto = True

    deployment_id = fields.Many2one(
        'exhibition.deployment', string='Déploiement', required=True,
        index=True, ondelete='cascade', check_company=True)
    # Direct company field, NOT required / NOT related: inherited from
    # the deployment in create() (house standard for child lines).
    company_id = fields.Many2one(
        'res.company', string='Société', required=False, index=True,
        ondelete='restrict')
    sequence = fields.Integer(string='Séquence', default=10)
    kind = fields.Selection(
        [('montage', 'Montage'),
         ('dismantling', 'Démontage')],
        string='Type', required=True)
    name = fields.Char(string='Étape', required=True)
    is_mandatory = fields.Boolean(string='Obligatoire', default=False)
    is_done = fields.Boolean(string='Faite', default=False)
    completed_by_id = fields.Many2one(
        'res.users', string='Faite par', readonly=True,
        ondelete='set null', check_company=False)
    completed_at = fields.Datetime(string='Faite le', readonly=True)
    notes = fields.Text(string='Notes')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            deployment_id = _ref_id(vals.get('deployment_id'))
            if deployment_id and not vals.get('company_id'):
                deployment = self.env['exhibition.deployment'] \
                    .browse(deployment_id)
                if deployment.exists():
                    vals['company_id'] = deployment.company_id.id
            # A line created already done carries its server stamp.
            if vals.get('is_done'):
                vals.setdefault('completed_by_id', self.env.user.id)
                vals.setdefault('completed_at', fields.Datetime.now())
        return super().create(vals_list)

    def write(self, vals):
        vals = dict(vals)
        # Server-side completion stamp, set/cleared here (never onchange).
        if 'is_done' in vals:
            if vals['is_done']:
                vals.setdefault('completed_by_id', self.env.user.id)
                vals.setdefault('completed_at', fields.Datetime.now())
            else:
                vals.setdefault('completed_by_id', False)
                vals.setdefault('completed_at', False)
        return super().write(vals)

    def unlink(self):
        locked_states = (
            'assembled', 'live', 'dismantling', 'returned_check',
            'closed')
        for line in self:
            if line.is_mandatory \
                    and line.deployment_id.state in locked_states:
                raise ValidationError(_(
                    'L\'étape obligatoire « %(step)s » ne peut pas être '
                    'supprimée : le déploiement est déjà monté '
                    '(« %(deployment)s »).',
                    step=line.name,
                    deployment=line.deployment_id.display_name))
        return super().unlink()

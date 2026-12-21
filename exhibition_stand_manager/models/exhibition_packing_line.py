# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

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


class ExhibitionPackingLine(models.Model):
    _name = 'exhibition.packing.line'
    _description = 'Ligne de contenu de caisse'
    _order = 'id'
    _check_company_auto = True

    case_id = fields.Many2one(
        'exhibition.packing.case', string='Caisse', required=True,
        index=True, ondelete='cascade', check_company=True)
    element_id = fields.Many2one(
        'exhibition.stand.element', string='Élément', required=True,
        index=True, ondelete='restrict', check_company=True)
    # View-domain helper only (domain on element_id in the form view).
    stand_id = fields.Many2one(
        'exhibition.stand', string='Stand',
        related='case_id.stand_id', store=False)
    # Direct company field, NOT required / NOT related: inherited from
    # the case in create() (house standard for child lines).
    company_id = fields.Many2one(
        'res.company', string='Société', required=False, index=True,
        ondelete='restrict')
    quantity = fields.Integer(
        string='Quantité colisée', required=True, default=1)

    _sql_constraints = [
        ('exhibition_packing_line_case_element_unique',
         'UNIQUE(case_id, element_id)',
         'Cet élément est déjà présent dans cette caisse.'),
    ]

    def _check_case_not_reserving(self):
        """Block content changes while the case is on a live deployment."""
        for line in self:
            reserving = line.case_id.deployment_ids.filtered(
                lambda deployment: deployment.state in RESERVING_STATES)
            if reserving:
                raise ValidationError(_(
                    'La caisse « %(code)s » est utilisée par le '
                    'déploiement en cours (%(name)s) : son contenu ne '
                    'peut pas être modifié.',
                    code=line.case_id.case_code,
                    name=reserving[0].display_name))

    @api.model_create_multi
    def create(self, vals_list):
        seen = set()
        for vals in vals_list:
            case_id = _ref_id(vals.get('case_id'))
            element_id = _ref_id(vals.get('element_id'))
            if case_id:
                if not vals.get('company_id'):
                    case = self.env['exhibition.packing.case'].browse(case_id)
                    if case.exists():
                        vals['company_id'] = case.company_id.id
                reserving_case = self.env['exhibition.packing.case'] \
                    .browse(case_id)
                if reserving_case.exists() and reserving_case.deployment_ids \
                        .filtered(lambda d: d.state in RESERVING_STATES):
                    raise ValidationError(_(
                        'La caisse « %(code)s » est utilisée par un '
                        'déploiement en cours : son contenu ne peut pas '
                        'être modifié.',
                        code=reserving_case.case_code))
            key = (case_id, element_id)
            if key in seen:
                raise ValidationError(_(
                    'Même élément deux fois dans la même caisse dans '
                    'le lot de création.'))
            seen.add(key)
            if case_id and element_id:
                # sudo(): existence check only, on caller-supplied
                # values (see exhibition.stand.create).
                existing = self.sudo().search([
                    ('case_id', '=', case_id),
                    ('element_id', '=', element_id),
                ], limit=1)
                if existing:
                    raise ValidationError(_(
                        'Cet élément est déjà présent dans la caisse '
                        '« %(code)s ».', code=existing.case_id.case_code))
        return super().create(vals_list)

    def write(self, vals):
        self._check_case_not_reserving()
        return super().write(vals)

    def unlink(self):
        self._check_case_not_reserving()
        return super().unlink()

    @api.constrains('quantity')
    def _check_quantity_positive(self):
        for line in self:
            if (line.quantity or 0) <= 0:
                raise ValidationError(_(
                    'La quantité colisée doit être supérieure à zéro.'))

    @api.constrains('case_id', 'element_id')
    def _check_element_belongs_to_case_stand(self):
        for line in self:
            if line.case_id and line.element_id \
                    and line.element_id.stand_id != line.case_id.stand_id:
                raise ValidationError(_(
                    'L\'élément « %(element)s » n\'appartient pas au '
                    'stand de la caisse « %(code)s ».',
                    element=line.element_id.name,
                    code=line.case_id.case_code))

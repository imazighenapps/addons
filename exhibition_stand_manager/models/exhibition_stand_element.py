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


class ExhibitionStandElement(models.Model):
    _name = 'exhibition.stand.element'
    _description = 'Élément constitutif du stand'
    _order = 'sequence, id'
    _check_company_auto = True

    stand_id = fields.Many2one(
        'exhibition.stand', string='Stand', required=True, index=True,
        ondelete='cascade', check_company=True)
    # Direct company field, deliberately NOT required and NOT related:
    # a NOT NULL related field breaks nested inserts, so the company is
    # inherited from the stand in create() (house standard).
    company_id = fields.Many2one(
        'res.company', string='Société', required=False, index=True,
        ondelete='restrict')
    sequence = fields.Integer(string='Séquence', default=10)
    element_type = fields.Selection(
        [('structure', 'Structure'),
         ('partition', 'Cloison'),
         ('counter', 'Comptoir'),
         ('graphic', 'Graphique'),
         ('furniture', 'Mobilier'),
         ('av', 'Audiovisuel'),
         ('electrical', 'Électrique'),
         ('other', 'Autre')],
        string='Type', required=True, default='structure')
    name = fields.Char(string='Désignation', required=True)
    product_id = fields.Many2one(
        'product.product', string='Produit lié',
        ondelete='set null', check_company=False)
    quantity_required = fields.Integer(
        string='Quantité requise', required=True, default=1)
    condition = fields.Selection(
        [('good', 'Bon état'),
         ('to_repair', 'À réparer'),
         ('retired', 'Retiré')],
        string='État', default='good')
    notes = fields.Text(string='Notes')
    packing_line_ids = fields.One2many(
        'exhibition.packing.line', 'element_id', string='Lignes de colisage')
    packed_quantity = fields.Integer(
        string='Quantité colisée (toutes caisses)',
        compute='_compute_packed_quantity', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            stand_id = _ref_id(vals.get('stand_id'))
            if stand_id and not vals.get('company_id'):
                stand = self.env['exhibition.stand'].browse(stand_id)
                if stand.exists():
                    vals['company_id'] = stand.company_id.id
        return super().create(vals_list)

    @api.constrains('quantity_required')
    def _check_quantity_required_positive(self):
        for element in self:
            if (element.quantity_required or 0) <= 0:
                raise ValidationError(_(
                    'La quantité requise d\'un élément doit être '
                    'supérieure à zéro.'))

    @api.constrains('company_id', 'stand_id')
    def _check_company_matches_stand(self):
        for element in self:
            if element.company_id and element.stand_id \
                    and element.company_id != element.stand_id.company_id:
                raise ValidationError(_(
                    'La société de l\'élément « %(name)s » doit être '
                    'celle du stand.', name=element.name))

    @api.depends('packing_line_ids.quantity')
    def _compute_packed_quantity(self):
        for element in self:
            element.packed_quantity = sum(
                line.quantity or 0 for line in element.packing_line_ids)

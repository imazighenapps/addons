# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Fields frozen once the line is invoiced (§12.9/§13.3).
IMMUTABLE_FIELDS = ('product_id', 'name', 'quantity', 'price_unit')


def _ref_id(value):
    """Extract a record id from a create() value (int or x2many tuple)."""
    if not value:
        return False
    if isinstance(value, (list, tuple)):
        return value[1] if len(value) > 1 else False
    return getattr(value, 'id', value)


class ExhibitionDeploymentServiceLine(models.Model):
    _name = 'exhibition.deployment.service.line'
    _description = 'Service facturable du déploiement'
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
    product_id = fields.Many2one(
        'product.product', string='Produit', required=True, index=True,
        ondelete='restrict', check_company=False)
    name = fields.Char(
        string='Libellé',
        help='Libellé de la ligne de facture ; à défaut, nom du produit.')
    quantity = fields.Float(
        string='Quantité', required=True, default=1.0,
        digits='Product Unit')
    price_unit = fields.Monetary(
        string='Prix unitaire', required=True, default=0.0,
        currency_field='currency_id')
    subtotal = fields.Monetary(
        string='Sous-total', compute='_compute_subtotal',
        currency_field='currency_id', readonly=True)
    invoice_line_id = fields.Many2one(
        'account.move.line', string='Ligne de facture', readonly=True,
        index=True, ondelete='set null', copy=False,
        help='Critère d\'autorité : ligne facturée si renseigné.')
    invoice_id = fields.Many2one(
        'account.move', string='Facture',
        related='invoice_line_id.move_id', store=True, readonly=True,
        index=True)
    is_invoiced = fields.Boolean(
        string='Facturée', compute='_compute_is_invoiced', store=True,
        readonly=True)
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
            if not vals.get('name') and vals.get('product_id'):
                product = self.env['product.product'].browse(
                    _ref_id(vals['product_id']))
                if product.exists():
                    vals['name'] = product.name
        return super().create(vals_list)

    def write(self, vals):
        # A billed line is frozen: product, label, quantity and price.
        # Marking invoice_line_id itself (billing action) stays allowed.
        touched = [field_name for field_name in IMMUTABLE_FIELDS
                   if field_name in vals]
        if touched:
            for line in self:
                if line.invoice_line_id:
                    raise ValidationError(_(
                        'Cette ligne de service est déjà facturée '
                        '(facture %(invoice)s) : produit, quantité et '
                        'prix ne peuvent plus être modifiés.',
                        invoice=line.invoice_id.name
                        or line.invoice_id.id))
        return super().write(vals)

    def unlink(self):
        for line in self:
            if line.invoice_line_id:
                raise ValidationError(_(
                    'Une ligne de service facturée ne peut pas être '
                    'supprimée (facture %(invoice)s).',
                    invoice=line.invoice_id.name
                    or line.invoice_id.id))
        return super().unlink()

    @api.constrains('quantity', 'price_unit')
    def _check_quantity_price(self):
        for line in self:
            if (line.quantity or 0) <= 0:
                raise ValidationError(_(
                    'La quantité d\'une ligne de service doit être '
                    'supérieure à zéro.'))
            if (line.price_unit or 0) < 0:
                raise ValidationError(_(
                    'Le prix unitaire d\'une ligne de service ne peut '
                    'pas être négatif.'))

    @api.constrains('product_id', 'deployment_id')
    def _check_product_company(self):
        for line in self:
            product_company = line.product_id.company_id \
                if line.product_id else False
            deployment_company = line.deployment_id.company_id \
                if line.deployment_id else False
            if product_company and deployment_company \
                    and product_company != deployment_company:
                raise ValidationError(_(
                    'Le produit « %(product)s » appartient à une autre '
                    'société que le déploiement.',
                    product=line.product_id.name))

    @api.depends('quantity', 'price_unit')
    def _compute_subtotal(self):
        for line in self:
            amount = (line.quantity or 0.0) * (line.price_unit or 0.0)
            currency = line.currency_id or self.env.company.currency_id
            line.subtotal = currency.round(amount) if currency else amount

    @api.depends('invoice_line_id')
    def _compute_is_invoiced(self):
        for line in self:
            line.is_invoiced = bool(line.invoice_line_id)

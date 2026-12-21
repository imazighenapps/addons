# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


def _is_restoration_manager(env):
    """True when the current user may approve lines (managers/superuser)."""
    if env.su:
        return True
    try:
        return env.user.has_group(
            'damage_restoration_manager.group_restoration_manager')
    except Exception:  # pragma: no cover - group not loaded yet
        return False


class RestorationJobLine(models.Model):
    _name = 'restoration.job.line'
    _description = 'Ligne de service d’un dossier de restauration'
    _order = 'id asc'
    _check_company_auto = True

    job_id = fields.Many2one(
        'restoration.job', string='Dossier', required=True, index=True,
        ondelete='cascade', check_company=True)
    # Related stored company: deliberately NOT required=True (see module
    # standards - a NOT NULL related field breaks nested inserts).
    company_id = fields.Many2one(
        'res.company', string='Société', related='job_id.company_id',
        store=True, readonly=True, index=True)
    currency_id = fields.Many2one(
        'res.currency', string='Devise', related='job_id.currency_id',
        store=True, readonly=True)
    product_id = fields.Many2one(
        'product.product', string='Produit', index=True, check_company=False,
        help='Produit service optionnel ; vide = prestation libre décrite '
             'par la description.')
    name = fields.Char(string='Description', required=True)
    quantity = fields.Float(string='Quantité', required=True, default=1.0)
    unit_price = fields.Monetary(
        string='Prix unitaire HT', required=True, default=0.0,
        currency_field='currency_id')
    subtotal = fields.Monetary(
        string='Sous-total HT', compute='_compute_subtotal', store=True,
        readonly=True, currency_field='currency_id')
    approval_state = fields.Selection(
        [('pending', 'En attente'),
         ('approved', 'Approuvée'),
         ('rejected', 'Refusée')],
        string='Approbation', required=True, default='pending', index=True)
    approved_by_id = fields.Many2one(
        'res.users', string='Approuvée par', readonly=True, index=True)
    approved_date = fields.Datetime(string='Date d\'approbation', readonly=True)
    rejection_reason = fields.Text(string='Motif de refus')
    invoice_id = fields.Many2one(
        'account.move', string='Facture', readonly=True, index=True,
        ondelete='restrict', copy=False,
        help='Facture brouillon créée depuis ce dossier. Posée uniquement '
             'par la génération automatique de facture.')
    is_invoiced = fields.Boolean(
        string='Facturée', compute='_compute_is_invoiced', store=True, readonly=True)
    notes = fields.Text(string='Notes')

    _sql_constraints = [
        ('restoration_job_line_quantity_positive',
         'CHECK(quantity > 0)',
         'La quantité d\'une ligne doit être supérieure à zéro.'),
        ('restoration_job_line_unit_price_non_negative',
         'CHECK(unit_price >= 0)',
         'Le prix unitaire HT d\'une ligne ne peut pas être négatif.'),
    ]

    # ------------------------------------------------------------------
    # Computes / onchange
    # ------------------------------------------------------------------
    @api.depends('quantity', 'unit_price')
    def _compute_subtotal(self):
        for line in self:
            amount = (line.quantity or 0.0) * (line.unit_price or 0.0)
            currency = line.currency_id or self.env.company.currency_id
            line.subtotal = currency.round(amount) if currency else amount

    @api.depends('invoice_id')
    def _compute_is_invoiced(self):
        for line in self:
            line.is_invoiced = bool(line.invoice_id)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.name = self.product_id.name
            self.unit_price = self.product_id.lst_price or 0.0

    # ------------------------------------------------------------------
    # Create / write guards (approval rights, invoiced immutability)
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        is_manager = _is_restoration_manager(self.env)
        for vals in vals_list:
            state = vals.get('approval_state') or 'pending'
            if state != 'pending' and not is_manager:
                raise AccessError(_(
                    'Seul un manager restauration peut créer une ligne '
                    'approuvée ou refusée.'))
            if state == 'approved' and is_manager:
                vals.setdefault('approved_by_id', self.env.user.id)
                vals.setdefault('approved_date', fields.Datetime.now())
                vals.setdefault('rejection_reason', False)
            elif state == 'rejected' and is_manager:
                vals.setdefault('approved_by_id', False)
                vals.setdefault('approved_date', False)
        return super().create(vals_list)

    def write(self, vals):
        is_manager = _is_restoration_manager(self.env)
        internal = bool(self.env.context.get('restoration_from_invoice'))
        for line in self:
            if line.invoice_id:
                immutable = [
                    field_name for field_name in (
                        'quantity', 'unit_price', 'product_id', 'name',
                        'approval_state')
                    if field_name in vals
                ]
                if immutable:
                    raise ValidationError(_(
                        'Cette ligne est déjà facturée (facture %(invoice)s) : '
                        'quantité, prix, produit, description et état '
                        'd\'approbation ne peuvent plus être modifiés.',
                        invoice=line.invoice_id.name or line.invoice_id.id))
            if 'invoice_id' in vals and not internal:
                raise AccessError(_(
                    'La facture liée à une ligne est posée uniquement par '
                    'la génération automatique de facture depuis le dossier.'))
            if 'approval_state' in vals \
                    and vals['approval_state'] != line.approval_state \
                    and not is_manager:
                raise AccessError(_(
                    'Seul un manager restauration peut approuver, refuser '
                    'ou remettre une ligne en attente.'))
        vals = dict(vals)
        if 'approval_state' in vals and is_manager:
            new_state = vals['approval_state']
            if new_state == 'approved':
                vals.setdefault('approved_by_id', self.env.user.id)
                vals.setdefault('approved_date', fields.Datetime.now())
                vals.setdefault('rejection_reason', False)
            elif new_state == 'rejected':
                vals.setdefault('approved_by_id', False)
                vals.setdefault('approved_date', False)
            elif new_state == 'pending':
                vals['approved_by_id'] = vals.get('approved_by_id', False)
                vals['approved_date'] = vals.get('approved_date', False)
                if 'rejection_reason' not in vals:
                    vals['rejection_reason'] = False
        return super().write(vals)

    def unlink(self):
        for line in self:
            if line.invoice_id:
                raise UserError(_(
                    'Une ligne facturée ne peut pas être supprimée '
                    '(facture %(invoice)s).',
                    invoice=line.invoice_id.name or line.invoice_id.id))
        return super().unlink()

    # ------------------------------------------------------------------
    # Python constraints
    # ------------------------------------------------------------------
    @api.constrains('quantity', 'unit_price')
    def _check_quantity_price(self):
        for line in self:
            if (line.quantity or 0) <= 0:
                raise ValidationError(_(
                    'La quantité d\'une ligne doit être supérieure à zéro.'))
            if (line.unit_price or 0) < 0:
                raise ValidationError(_(
                    'Le prix unitaire HT d\'une ligne ne peut pas être '
                    'négatif.'))

    @api.constrains('approval_state', 'rejection_reason', 'invoice_id')
    def _check_approval_coherence(self):
        for line in self:
            if line.approval_state == 'rejected' \
                    and not (line.rejection_reason or '').strip():
                raise ValidationError(_(
                    'Une ligne refusée doit porter un motif de refus.'))
            if line.invoice_id and line.approval_state != 'approved':
                raise ValidationError(_(
                    'Une ligne facturée doit être approuvée.'))

    # ------------------------------------------------------------------
    # Approval buttons (manager only, re-checked server-side)
    # ------------------------------------------------------------------
    def _check_manager(self):
        if not _is_restoration_manager(self.env):
            raise AccessError(_(
                'Seul un manager restauration peut approuver ou refuser '
                'les lignes d\'un dossier.'))

    def action_approve(self):
        self._check_manager()
        for line in self:
            if line.invoice_id:
                raise UserError(_(
                    'Une ligne déjà facturée ne peut plus changer d\'état '
                    'd\'approbation.'))
            line.write({
                'approval_state': 'approved',
                'approved_by_id': self.env.user.id,
                'approved_date': fields.Datetime.now(),
                'rejection_reason': False,
            })
        return True

    def action_reject(self, rejection_reason=None):
        self._check_manager()
        for line in self:
            if line.invoice_id:
                raise UserError(_(
                    'Une ligne déjà facturée ne peut plus changer d\'état '
                    'd\'approbation.'))
            reason = rejection_reason or line.rejection_reason
            if not (reason or '').strip():
                raise UserError(_(
                    'Indiquez un motif de refus avant de refuser cette ligne.'))
            line.write({
                'approval_state': 'rejected',
                'approved_by_id': False,
                'approved_date': False,
                'rejection_reason': reason,
            })
        return True

    def action_reset_to_pending(self):
        """Manager-only: put a not-yet-invoiced line back to pending."""
        self._check_manager()
        for line in self:
            if line.invoice_id:
                raise UserError(_(
                    'Une ligne déjà facturée ne peut plus repasser en '
                    'attente.'))
            line.write({
                'approval_state': 'pending',
                'approved_by_id': False,
                'approved_date': False,
                'rejection_reason': False,
            })
        return True

    # Alias kept for frontend convenience.
    action_set_pending = action_reset_to_pending

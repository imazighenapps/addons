# -*- coding: utf-8 -*-
"""Cartons appartenant au client et leur contenu — ``hl.client_box`` / ``hl.client_box.line``.

Un carton est ancré à la propriété et au partenaire, jamais à un contrat
(le contrat n'apparaît que sur les mouvements de stockage). Son état et
son emplacement courants sont ceux du dernier mouvement.
"""

from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .hl_utils import (
    assign_sequences,
    check_access_guard,
    check_code_uniqueness,
    inherit_company_id,
)


class HlClientBox(models.Model):
    _name = 'hl.client_box'
    _description = 'Carton du client'
    _order = 'code, id'
    _rec_name = 'code'

    code = fields.Char(required=True, default=False)
    label = fields.Char(string='Libellé')
    property_id = fields.Many2one(
        'hl.property', required=True, ondelete='restrict', index=True,
        check_company=True, string='Propriété')
    partner_id = fields.Many2one(
        'res.partner', related='property_id.partner_id', store=True,
        readonly=True, string='Client propriétaire')
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        index=True, ondelete='restrict')
    line_ids = fields.One2many('hl.client_box.line', 'box_id', string='Contenu')
    total_quantity = fields.Integer(
        compute='_compute_total_quantity', store=True, string='Quantité totale')
    contents_summary = fields.Char(
        compute='_compute_contents_summary', string='Résumé du contenu')
    storage_move_ids = fields.One2many(
        'hl.storage_move', 'box_id', string='Mouvements')
    box_state = fields.Selection([
        ('at_customer', 'Chez le client'),
        ('in_storage', 'En stock'),
    ], compute='_compute_box_state', store=True, default='at_customer',
        string='État courant')
    storage_location = fields.Char(
        compute='_compute_box_state', store=True, string='Emplacement courant')
    last_move_date = fields.Datetime(
        compute='_compute_box_state', store=True, string='Dernier mouvement')
    notes = fields.Text()
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('hl_client_box_code_company_unique',
         'UNIQUE(code, company_id)',
         'Le code de carton existe déjà pour cette société.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        assign_sequences(self.env, vals_list, 'code', 'hl.client_box')
        check_code_uniqueness(self.env, 'hl.client_box', 'code', vals_list)
        return super().create(vals_list)

    @api.depends('line_ids.quantity')
    def _compute_total_quantity(self):
        for record in self:
            record.total_quantity = sum(record.line_ids.mapped('quantity'))

    @api.depends('line_ids.zone_id', 'line_ids.color',
                 'line_ids.description', 'line_ids.quantity')
    def _compute_contents_summary(self):
        for record in self:
            parts = []
            for line in record.line_ids:
                bits = []
                if line.zone_id:
                    bits.append(line.zone_id.name)
                if line.color:
                    bits.append(line.color)
                bits.append('%s ×%s' % (line.description, line.quantity))
                parts.append(' — '.join(bits))
            record.contents_summary = '; '.join(parts)

    @api.depends('storage_move_ids.move_type', 'storage_move_ids.move_date',
                 'storage_move_ids.storage_location')
    def _compute_box_state(self):
        """État/emplacement = dernier mouvement par (move_date, id)."""
        for record in self:
            moves = record.storage_move_ids
            if not moves:
                record.box_state = 'at_customer'
                record.storage_location = False
                record.last_move_date = False
                continue
            last_move = max(
                moves, key=lambda move: (move.move_date or datetime.min, move.id))
            record.box_state = (
                'in_storage' if last_move.move_type == 'in' else 'at_customer')
            record.storage_location = last_move.storage_location or False
            record.last_move_date = last_move.move_date or False

    def unlink(self):
        check_access_guard(self, 'unlink')
        for record in self:
            if record.storage_move_ids:
                raise ValidationError(_(
                    'Le carton « %(code)s » a des mouvements de stockage : '
                    'il ne peut pas être supprimé.', code=record.code))
        return super().unlink()


class HlClientBoxLine(models.Model):
    _name = 'hl.client_box.line'
    _description = 'Ligne de contenu de carton'
    _order = 'sequence, id'

    box_id = fields.Many2one(
        'hl.client_box', required=True, ondelete='cascade', index=True,
        check_company=True, string='Carton')
    company_id = fields.Many2one(
        'res.company', ondelete='restrict', index=True, string='Société')
    sequence = fields.Integer(default=10)
    zone_id = fields.Many2one(
        'hl.property.zone', ondelete='set null', string='Zone',
        check_company=True)
    property_id = fields.Many2one(
        'hl.property', related='box_id.property_id', string='Propriété')
    color = fields.Char(string='Couleur')
    description = fields.Char(required=True)
    quantity = fields.Integer(required=True, default=1)
    notes = fields.Text()

    _sql_constraints = [
        ('hl_client_box_line_quantity_positive',
         'CHECK(quantity > 0)',
         'La quantité d’une ligne de contenu doit être supérieure à zéro.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(self.env, vals_list, 'box_id', 'hl.client_box')
        # Gardes pré-création (avant le CHECK SQL) : quantité et cohérence
        # zone ↔ propriété du carton.
        box_ids = {vals['box_id'] for vals in vals_list if vals.get('box_id')}
        zone_ids = {vals['zone_id'] for vals in vals_list if vals.get('zone_id')}
        boxes = self.env['hl.client_box'].browse(sorted(box_ids))
        zones = self.env['hl.property.zone'].browse(sorted(zone_ids))
        box_property = {box.id: box.property_id.id for box in boxes}
        zone_property = {zone.id: zone.property_id.id for zone in zones}
        for vals in vals_list:
            if (vals.get('quantity') or 1) <= 0:
                raise ValidationError(_(
                    'La quantité d’une ligne de contenu doit être '
                    'supérieure à zéro.'))
            if vals.get('zone_id') and vals.get('box_id'):
                if zone_property.get(vals['zone_id']) != box_property.get(
                        vals['box_id']):
                    raise ValidationError(_(
                        'La zone de la ligne n’appartient pas à la '
                        'propriété du carton.'))
        return super().create(vals_list)

    @api.constrains('zone_id', 'box_id', 'quantity')
    def _check_line_consistency(self):
        for record in self:
            if record.quantity <= 0:
                raise ValidationError(_(
                    'La quantité d’une ligne de contenu doit être '
                    'supérieure à zéro.'))
            if record.zone_id and record.box_id:
                if record.zone_id.property_id.id != record.box_id.property_id.id:
                    raise ValidationError(_(
                        'La zone de la ligne n’appartient pas à la '
                        'propriété du carton.'))

# -*- coding: utf-8 -*-
"""Propriétés (sites) et leurs zones — modèles ``hl.property`` / ``hl.property.zone``."""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .hl_utils import (
    assign_sequences,
    check_access_guard,
    check_code_uniqueness,
    inherit_company_id,
)


class HlProperty(models.Model):
    _name = 'hl.property'
    _description = 'Propriété — site du client'
    _order = 'name, id'
    _rec_name = 'name'

    name = fields.Char(required=True)
    code = fields.Char(required=True, default=False)
    partner_id = fields.Many2one(
        'res.partner', required=True, ondelete='restrict', index=True,
        check_company=True,
        string='Client propriétaire')
    property_type = fields.Selection([
        ('residential', 'Maison'),
        ('hotel', 'Hôtel'),
        ('retail', 'Centre commercial'),
        ('office', 'Agence / bureau'),
        ('other', 'Autre'),
    ], required=True, default='residential', string='Type de propriété')
    street = fields.Char()
    street2 = fields.Char()
    city = fields.Char(string='Ville')
    zip = fields.Char(string='Code postal')
    country_id = fields.Many2one(
        'res.country', ondelete='set null', string='Pays')
    contact_name = fields.Char(string='Contact sur place')
    contact_phone = fields.Char(string='Téléphone du contact')
    contact_email = fields.Char(string='E-mail du contact')
    access_type = fields.Selection([
        ('door', 'Accès porte'),
        ('ladder', 'Échelle requise'),
        ('both', 'Porte et échelle'),
        ('none', 'Aucun accès'),
    ], default='door', string="Type d'accès")
    access_notes = fields.Text(string="Notes d'accès")
    zone_ids = fields.One2many('hl.property.zone', 'property_id', string='Zones')
    zone_count = fields.Integer(
        compute='_compute_zone_count', store=True, string='Zones')
    box_ids = fields.One2many('hl.client_box', 'property_id', string='Cartons du client')
    box_count = fields.Integer(
        compute='_compute_box_count', store=True, string='Cartons')
    contract_ids = fields.One2many('hl.contract', 'property_id', string='Contrats')
    install_plan_ids = fields.One2many(
        'hl.install_plan', 'property_id', string="Plans d'installation")
    default_install_plan_id = fields.Many2one(
        'hl.install_plan', ondelete='set null', string="Plan par défaut",
        domain="[('property_id', '=', id)]", check_company=True)
    attachment_ids = fields.Many2many(
        'ir.attachment', relation='hl_property_attachment_rel',
        string='Photos de référence')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        index=True, ondelete='restrict')

    _sql_constraints = [
        ('hl_property_code_company_unique',
         'UNIQUE(code, company_id)',
         'Le code de propriété existe déjà pour cette société.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        assign_sequences(self.env, vals_list, 'code', 'hl.property')
        check_code_uniqueness(self.env, 'hl.property', 'code', vals_list)
        return super().create(vals_list)

    @api.depends('zone_ids')
    def _compute_zone_count(self):
        for record in self:
            record.zone_count = len(record.zone_ids)

    @api.depends('box_ids')
    def _compute_box_count(self):
        for record in self:
            record.box_count = len(record.box_ids)

    @api.constrains('default_install_plan_id')
    def _check_default_install_plan_property(self):
        for record in self:
            plan = record.default_install_plan_id
            if plan and plan.property_id.id != record.id:
                raise ValidationError(_(
                    'Le plan par défaut « %(plan)s » n’appartient pas à '
                    'cette propriété.', plan=plan.name))

    def unlink(self):
        check_access_guard(self, 'unlink')
        for record in self:
            if record.contract_ids or record.box_ids or record.install_plan_ids:
                raise ValidationError(_(
                    'La propriété « %(name)s » a des contrats, des cartons '
                    'ou des plans : elle ne peut pas être supprimée.',
                    name=record.name))
        return super().unlink()


class HlPropertyZone(models.Model):
    _name = 'hl.property.zone'
    _description = 'Zone d’une propriété'
    _order = 'sequence, id'

    property_id = fields.Many2one(
        'hl.property', required=True, ondelete='cascade', index=True,
        check_company=True, string='Propriété')
    company_id = fields.Many2one(
        'res.company', ondelete='restrict', index=True,
        string='Société')
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    zone_type = fields.Selection([
        ('roof', 'Toiture'),
        ('windows', 'Fenêtres'),
        ('trees', 'Arbres'),
        ('lawn', 'Pelouse'),
        ('facade', 'Façade'),
        ('interior', 'Intérieur'),
        ('other', 'Autre'),
    ], required=True, default='roof', string='Type de zone')
    notes = fields.Text()
    install_plan_line_ids = fields.One2many(
        'hl.install_plan.line', 'zone_id', string='Lignes de plan')
    client_box_line_ids = fields.One2many(
        'hl.client_box.line', 'zone_id', string='Lignes de contenu de cartons')

    @api.model_create_multi
    def create(self, vals_list):
        inherit_company_id(self.env, vals_list, 'property_id', 'hl.property')
        return super().create(vals_list)

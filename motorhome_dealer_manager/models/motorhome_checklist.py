# -*- coding: utf-8 -*-
"""Checklist templates and items (spec section 5.4). Scopes are
configurable; no brand- or country-specific checklist is hard-coded."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

CHECKLIST_SCOPE_SELECTION = [
    ('engine', 'Engine'),
    ('habitation', 'Habitation'),
    ('accessories', 'Accessories'),
    ('winterization', 'Winterization'),
    ('recommissioning', 'Recommissioning'),
]

class MotorhomeChecklistTemplate(models.Model):
    _name = 'motorhome.checklist.template'
    _description = 'Motorhome Checklist Template'
    _rec_name = 'name'
    _order = 'company_id, scope, name'

    name = fields.Char(string='Name', required=True, index=True)
    scope = fields.Selection(
        selection=CHECKLIST_SCOPE_SELECTION, string='Scope',
        required=True, default='habitation')
    company_id = fields.Many2one(
        comodel_name='res.company', string='Company', required=True,
        default=lambda self: self.env.company, ondelete='restrict',
        index=True)
    item_ids = fields.One2many(
        comodel_name='motorhome.checklist.item',
        inverse_name='template_id', string='Items')
    notes = fields.Text(string='Notes')

    _checklist_template_unique = models.Constraint(
        'unique(company_id, name, scope)',
        'A checklist template with this name already exists for this scope.',
    )

    @api.constrains('name', 'company_id', 'scope')
    def _constrains_template_unique(self):
        for record in self:
            duplicate = self.env['motorhome.checklist.template'].search([
                ('company_id', '=', record.company_id.id),
                ('name', '=', record.name),
                ('scope', '=', record.scope),
                ('id', '!=', record.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'A checklist template with this name already exists for this '
                    'scope. (%s)', record.name))

class MotorhomeChecklistItem(models.Model):
    _name = 'motorhome.checklist.item'
    _description = 'Motorhome Checklist Item'
    _order = 'template_id, sequence, id'

    template_id = fields.Many2one(
        comodel_name='motorhome.checklist.template', string='Template',
        required=True, ondelete='cascade', check_company=True)
    sequence = fields.Integer(string='Sequence', required=True, default=10)
    name = fields.Char(string='Name', required=True)
    is_required = fields.Boolean(string='Required', required=True,
                                 default=True)

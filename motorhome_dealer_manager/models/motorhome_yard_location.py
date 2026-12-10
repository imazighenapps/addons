# -*- coding: utf-8 -*-
"""Yard location: single-capacity parking slot (spec sections 5.2, 6, 7.4)."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class MotorhomeYardLocation(models.Model):
    _name = 'motorhome.yard.location'
    _description = 'Motorhome Yard Location'
    _rec_name = 'name'
    _order = 'company_id, name'

    name = fields.Char(string='Name', required=True, index=True)
    company_id = fields.Many2one(
        comodel_name='res.company', string='Company', required=True,
        default=lambda self: self.env.company, ondelete='restrict',
        index=True)
    active = fields.Boolean(string='Active', default=True)
    contract_ids = fields.One2many(
        comodel_name='motorhome.storage.contract',
        inverse_name='yard_location_id', string='Storage Contracts')
    active_contract_id = fields.Many2one(
        comodel_name='motorhome.storage.contract', string='Active Contract',
        compute='_compute_active_contract',
        search='_search_active_contract', readonly=True)
    occupied_unit_id = fields.Many2one(
        comodel_name='motorhome.unit', string='Occupied By Unit',
        related='active_contract_id.unit_id', readonly=True)
    occupied_partner_id = fields.Many2one(
        comodel_name='res.partner', string='Occupied By Partner',
        related='active_contract_id.partner_id', readonly=True)
    is_occupied = fields.Boolean(
        string='Occupied', compute='_compute_is_occupied',
        search='_search_is_occupied', readonly=True)

    _yard_location_company_name_unique = models.Constraint(
        'unique(company_id, name)',
        'Cet emplacement existe déjà dans cette société.',
    )

    # ------------------------------------------------------------------
    # Uniqueness of the name per company: Python guard (batch + database)
    # in addition to the SQL constraint above.
    # ------------------------------------------------------------------
    def _check_name_unique_vals(self, vals_list, exclude_ids=()):
        seen = {}
        for vals in vals_list:
            name = (vals.get('name') or '').strip()
            company_id = vals.get('company_id') or self.env.company.id
            if not name:
                continue
            key = (company_id, name)
            if key in seen:
                raise ValidationError(_(
                    'Cet emplacement existe déjà dans cette société. (%s)',
                    name))
            seen[key] = True
            existing = self.env['motorhome.yard.location'].search([
                ('company_id', '=', company_id),
                ('name', '=', name),
                ('id', 'not in', list(exclude_ids)),
            ], limit=1)
            if existing:
                raise ValidationError(_(
                    'Cet emplacement existe déjà dans cette société. (%s)',
                    name))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_name_unique_vals(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if 'name' in vals or 'company_id' in vals:
            # Check each record with its effective values.
            for record in self:
                effective = {
                    'name': vals.get('name', record.name),
                    'company_id': vals.get(
                        'company_id', record.company_id.id),
                }
                self._check_name_unique_vals(
                    [effective], exclude_ids=record.ids)
        return super().write(vals)

    @api.constrains('name', 'company_id')
    def _constrains_name_unique(self):
        for record in self:
            duplicate = self.env['motorhome.yard.location'].search([
                ('company_id', '=', record.company_id.id),
                ('name', '=', record.name),
                ('id', '!=', record.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'Cet emplacement existe déjà dans cette société. (%s)',
                    record.name))

    # ------------------------------------------------------------------
    # Occupancy computes (non-stored, with explicit search=, spec 7.4)
    # ------------------------------------------------------------------
    @api.depends('contract_ids', 'contract_ids.state')
    def _compute_active_contract(self):
        for location in self:
            actives = [contract for contract in location.contract_ids
                       if contract.state == 'active']
            if actives:
                # Earliest contract wins if legacy data holds several.
                location.active_contract_id = min(
                    actives, key=lambda contract: contract.id)
            else:
                location.active_contract_id = False

    @api.depends('active_contract_id')
    def _compute_is_occupied(self):
        for location in self:
            location.is_occupied = bool(location.active_contract_id)

    def _occupied_yard_ids(self):
        """Ids of yard locations holding an active contract."""
        contracts = self.env['motorhome.storage.contract'].search([
            ('state', '=', 'active'), ('yard_location_id', '!=', False)])
        return contracts.mapped('yard_location_id').ids

    def _active_contract_yard_map(self):
        """Map yard id -> earliest active contract id (via search only)."""
        contracts = self.env['motorhome.storage.contract'].search([
            ('state', '=', 'active'), ('yard_location_id', '!=', False)],
            order='id asc')
        result = {}
        for contract in contracts:
            result.setdefault(contract.yard_location_id.id, contract.id)
        return result

    def _search_active_contract(self, operator, value):
        yard_map = self._active_contract_yard_map()
        if operator in ('=', 'in'):
            values = value if operator == 'in' else [value]
            wanted_ids = set()
            for item in values or []:
                contract_id = item.id if hasattr(item, 'id') else item
                if contract_id:
                    wanted_ids.add(contract_id)
            if wanted_ids:
                yard_ids = [yard_id for yard_id, contract_id
                            in yard_map.items()
                            if contract_id in wanted_ids]
                return [('id', 'in', yard_ids)]
            # '=' False (or empty 'in'): yards without active contract.
            return [('id', 'not in', list(yard_map.keys()))]
        if operator in ('!=', 'not in'):
            values = value if operator == 'not in' else [value]
            unwanted_ids = set()
            for item in values or []:
                contract_id = item.id if hasattr(item, 'id') else item
                if contract_id:
                    unwanted_ids.add(contract_id)
            if unwanted_ids:
                yard_ids = [yard_id for yard_id, contract_id
                            in yard_map.items()
                            if contract_id not in unwanted_ids]
                return [('id', 'in', yard_ids)]
            # '!=' False: yards holding an active contract.
            return [('id', 'in', list(yard_map.keys()))]
        return [('id', 'in', [])]

    def _search_is_occupied(self, operator, value):
        occupied_ids = self._occupied_yard_ids()
        # Normalise boolean intent from operator/value pairs, including
        # the documented ('=', True) and ('in', [True]) cases.
        if operator == '=':
            want_occupied = value is True
        elif operator == '!=':
            want_occupied = value is False
        elif operator == 'in':
            values = list(value or [])
            if True in values and False in values:
                all_ids = self.env['motorhome.yard.location'].search(
                    []).ids
                return [('id', 'in', all_ids)]
            want_occupied = True in values
        elif operator == 'not in':
            values = list(value or [])
            if True in values and False in values:
                return [('id', 'in', [])]
            want_occupied = False in values
        else:
            return [('id', 'in', [])]
        if want_occupied:
            return [('id', 'in', occupied_ids)]
        return [('id', 'not in', occupied_ids)]

# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class RestorationEquipment(models.Model):
    _name = 'restoration.equipment'
    _description = 'Matériel de restauration'
    _order = 'name asc, serial_number asc'
    _inherit = ['mail.thread']

    name = fields.Char(string='Nom', required=True)
    serial_number = fields.Char(string='Numéro de série', required=True, index=True)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')
    category = fields.Selection(
        [('dehumidifier', 'Déshumidificateur'),
         ('fan', 'Ventilateur / sécheur d\'air'),
         ('air_scrubber', 'Purificateur d\'air'),
         ('heater', 'Chauffage'),
         ('other', 'Autre')],
        string='Catégorie', required=True, default='dehumidifier', index=True)
    state = fields.Selection(
        [('in_stock', 'En stock'),
         ('deployed', 'Déployé'),
         ('in_maintenance', 'En maintenance'),
         ('retired', 'Retiré du service')],
        string='État', required=True, default='in_stock', index=True,
        tracking=True)
    depot = fields.Char(string='Dépôt', required=True, default='Dépôt principal')
    purchase_date = fields.Date(string='Date d\'achat')
    current_placement_id = fields.Many2one(
        'restoration.placement', string='Placement courant',
        compute='_compute_current_placement', store=True, readonly=True, index=True)
    current_job_id = fields.Many2one(
        'restoration.job', string='Dossier courant',
        compute='_compute_current_placement', store=True, readonly=True, index=True)
    is_available = fields.Boolean(
        string='Disponible', compute='_compute_current_placement',
        store=True, readonly=True)
    placement_ids = fields.One2many(
        'restoration.placement', 'equipment_id', string='Placements')
    notes = fields.Text(string='Notes')
    active = fields.Boolean(string='Actif', default=True, index=True)

    _sql_constraints = [
        ('restoration_equipment_serial_company_unique',
         'UNIQUE(company_id, serial_number)',
         'Un équipement portant le même numéro de série existe déjà '
         'dans cette société.'),
    ]

    # ------------------------------------------------------------------
    # Serial number normalisation + uniqueness guard
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            serial = vals.get('serial_number')
            if isinstance(serial, str):
                vals['serial_number'] = serial.strip()
        return super().create(vals_list)

    def write(self, vals):
        if 'company_id' in vals:
            new_company = vals['company_id']
            new_company_id = new_company.id if hasattr(new_company, 'id') else new_company
            for record in self:
                if record.company_id.id != new_company_id:
                    raise ValidationError(_(
                        'La société d\'un équipement ne peut pas être '
                        'modifiée après création.'))
        if isinstance(vals.get('serial_number'), str):
            vals = dict(vals)
            vals['serial_number'] = vals['serial_number'].strip()
        return super().write(vals)

    @api.constrains('serial_number', 'company_id')
    def _check_serial_unique(self):
        for equipment in self:
            cleaned = (equipment.serial_number or '').strip()
            if not cleaned or not equipment.company_id:
                continue
            duplicate = self.env['restoration.equipment'].search([
                ('company_id', '=', equipment.company_id.id),
                ('serial_number', '=', cleaned),
                ('id', '!=', equipment.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'Un autre équipement de cette société porte déjà '
                    'le numéro de série %(serial)s.',
                    serial=cleaned))

    @api.constrains('state')
    def _check_state_no_active_placement(self):
        for equipment in self:
            if equipment.state == 'deployed':
                continue
            has_active = self.env['restoration.placement'].search([
                ('equipment_id', '=', equipment.id),
                ('state', '=', 'active'),
            ], limit=1)
            if has_active:
                raise ValidationError(_(
                    'L\'équipement %(name)s est actuellement déployé sur '
                    'le dossier %(job)s : son état ne peut pas passer à '
                    '%(state)s tant que le placement est actif.',
                    name=equipment.name,
                    job=has_active.job_id.name or has_active.job_id.id,
                    state=equipment.state))

    # ------------------------------------------------------------------
    # Current placement / availability (stored computes)
    # ------------------------------------------------------------------
    @api.depends('placement_ids.state', 'placement_ids.job_id', 'state', 'active')
    def _compute_current_placement(self):
        for equipment in self:
            active_placements = equipment.placement_ids.filtered(
                lambda placement: placement.state == 'active')
            current = active_placements[:1]
            equipment.current_placement_id = current.id if current else False
            equipment.current_job_id = current.job_id.id if current else False
            equipment.is_available = bool(
                equipment.state == 'in_stock' and equipment.active)

    # ------------------------------------------------------------------
    # State synchronisation from placements (spec section 11.3)
    # ------------------------------------------------------------------
    def _sync_state_from_placements(self):
        """Align ``state`` with the existence of an active placement.

        Algorithm: active placement -> ``deployed``; no active placement
        and currently ``deployed`` -> ``in_stock``; otherwise the
        current state (``in_maintenance`` / ``retired``) is preserved.

        The write is done with ``sudo()`` on purpose and restricted to
        the single ``state`` field: a plain restoration user may create
        or retrieve a placement (which legitimately changes this state)
        but has no direct write access on the fleet.  No other field is
        touched by this system synchronisation.
        """
        for equipment in self:
            has_active = bool(self.env['restoration.placement'].search([
                ('equipment_id', '=', equipment.id),
                ('state', '=', 'active'),
            ], limit=1))
            if has_active and equipment.state != 'deployed':
                equipment.sudo().write({'state': 'deployed'})
            elif not has_active and equipment.state == 'deployed':
                equipment.sudo().write({'state': 'in_stock'})
        return True

    # ------------------------------------------------------------------
    # Manual state buttons
    # ------------------------------------------------------------------
    def _has_active_placement(self):
        self.ensure_one()
        return bool(self.env['restoration.placement'].search([
            ('equipment_id', '=', self.id),
            ('state', '=', 'active'),
        ], limit=1))

    def action_set_maintenance(self):
        for equipment in self:
            if equipment.state != 'in_stock':
                raise UserError(_(
                    'Seul un équipement en stock peut être mis en '
                    'maintenance. Reprenez d\'abord le matériel déployé.'))
            if equipment._has_active_placement():
                raise UserError(_(
                    'L\'équipement %(name)s a un placement actif : '
                    'reprenez-le avant de le mettre en maintenance.',
                    name=equipment.name))
            equipment.write({'state': 'in_maintenance'})
        return True

    def action_set_in_stock(self):
        for equipment in self:
            if equipment.state != 'in_maintenance':
                raise UserError(_(
                    'Seul un équipement en maintenance peut être remis '
                    'en stock.'))
            if equipment._has_active_placement():
                raise UserError(_(
                    'L\'équipement %(name)s a un placement actif : '
                    'reprenez-le avant de le remettre en stock.',
                    name=equipment.name))
            equipment.write({'state': 'in_stock'})
        return True

    def action_retire(self):
        for equipment in self:
            if equipment.state not in ('in_stock', 'in_maintenance'):
                raise UserError(_(
                    'Seul un équipement en stock ou en maintenance peut '
                    'être retiré du service.'))
            if equipment._has_active_placement():
                raise UserError(_(
                    'L\'équipement %(name)s a un placement actif : '
                    'reprenez-le avant de le retirer du service.',
                    name=equipment.name))
            equipment.write({'state': 'retired'})
        return True

    def unlink(self):
        for equipment in self:
            if equipment.placement_ids:
                raise UserError(_(
                    'L\'équipement %(name)s (%(serial)s) a des placements '
                    'dans l\'historique : il ne peut pas être supprimé.',
                    name=equipment.name, serial=equipment.serial_number))
        return super().unlink()

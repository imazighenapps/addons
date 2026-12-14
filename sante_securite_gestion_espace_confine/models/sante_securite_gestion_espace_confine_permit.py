# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionEspaceConfinePermit(models.Model):
    _name = 'sante_securite_gestion_espace_confine_permit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Confined Space Entry Permit'
    _order = 'entry_datetime desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('authorized', 'Authorized'), ('in_progress', 'In Progress'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    space_id = fields.Many2one('sante_securite_gestion_espace_confine_space', string="Confined Space", required=True, index=True, ondelete='restrict')
    entry_datetime = fields.Datetime(string="Planned Entry", required=True)
    exit_datetime = fields.Datetime(string="Exit Time")
    supervisor_id = fields.Many2one('res.users', string="Supervisor", required=True, ondelete='restrict')
    attendant_name = fields.Char(string="Attendant", required=True)
    o2_pct = fields.Float(string="O2 (%)", digits=(16, 2))
    lel_pct = fields.Float(string="LEL (%)", digits=(16, 2))
    h2s_ppm = fields.Float(string="H2S (ppm)", digits=(16, 2))
    co_ppm = fields.Float(string="CO (ppm)", digits=(16, 2))
    atmosphere_safe = fields.Boolean(string="Atmosphere Safe", compute='_compute_atmosphere_safe', store=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('o2_pct', 'lel_pct', 'h2s_ppm', 'co_ppm')
    def _compute_atmosphere_safe(self):
        for record in self:
            record.atmosphere_safe = bool((record.o2_pct or 0.0) >= 19.5 and (record.o2_pct or 0.0) <= 23.5 and (record.lel_pct or 0.0) < 10.0 and (record.h2s_ppm or 0.0) < 10.0 and (record.co_ppm or 0.0) < 25.0)

    @api.constrains('o2_pct')
    def _check_o2_pct(self):
        for record in self:
            if record.o2_pct is not None and not (0.0 <= record.o2_pct <= 25.0):
                raise ValidationError('O2 reading must be between 0 and 25 percent.')

    @api.constrains('lel_pct')
    def _check_lel_pct(self):
        for record in self:
            if record.lel_pct is not None and not (0.0 <= record.lel_pct <= 100.0):
                raise ValidationError('LEL must be between 0 and 100 percent.')

    @api.constrains('h2s_ppm')
    def _check_h2s_ppm(self):
        for record in self:
            if (record.h2s_ppm or 0.0) < 0:
                raise ValidationError('H2S cannot be negative.')

    @api.constrains('co_ppm')
    def _check_co_ppm(self):
        for record in self:
            if (record.co_ppm or 0.0) < 0:
                raise ValidationError('CO cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_espace_confine_permit') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'authorized'})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

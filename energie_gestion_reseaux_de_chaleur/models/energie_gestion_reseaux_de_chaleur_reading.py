# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnergieGestionReseauxDeChaleurReading(models.Model):
    _name = 'energie_gestion_reseaux_de_chaleur_reading'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Heat Energy Reading'
    _order = 'reading_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    substation_id = fields.Many2one('energie_gestion_reseaux_de_chaleur_substation', string="Substation", required=True, index=True, ondelete='restrict')
    reading_date = fields.Date(string="Reading Date", required=True, default=fields.Date.context_today)
    energy_delivered_mwh = fields.Float(string="Energy Delivered (MWh)", required=True, digits=(16, 3))
    energy_billed_mwh = fields.Float(string="Energy Billed (MWh)", digits=(16, 3))
    loss_mwh = fields.Float(string="Loss (MWh)", compute='_compute_loss_mwh', store=True, digits=(16, 3))
    loss_pct = fields.Float(string="Loss (%)", compute='_compute_loss_pct', store=True, digits=(16, 2))
    flow_m3 = fields.Float(string="Volume (m3)", digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('energy_delivered_mwh', 'energy_billed_mwh')
    def _compute_loss_mwh(self):
        for record in self:
            record.loss_mwh = round(max((record.energy_delivered_mwh or 0.0) - (record.energy_billed_mwh or 0.0), 0.0), 3)

    @api.depends('energy_delivered_mwh', 'energy_billed_mwh')
    def _compute_loss_pct(self):
        for record in self:
            record.loss_pct = round(((record.energy_delivered_mwh - record.energy_billed_mwh) / record.energy_delivered_mwh * 100.0), 2) if record.energy_delivered_mwh else 0.0

    @api.constrains('energy_delivered_mwh')
    def _check_energy_delivered_mwh(self):
        for record in self:
            if record.energy_delivered_mwh is not None and record.energy_delivered_mwh < 0:
                raise ValidationError('Delivered energy cannot be negative.')

    @api.constrains('energy_billed_mwh')
    def _check_energy_billed_mwh(self):
        for record in self:
            if (record.energy_billed_mwh or 0.0) > (record.energy_delivered_mwh or 0.0):
                raise ValidationError('Billed energy cannot exceed delivered energy.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'energie_gestion_reseaux_de_chaleur_reading') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'validated'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

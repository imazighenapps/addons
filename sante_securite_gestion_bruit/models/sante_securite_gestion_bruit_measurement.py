# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionBruitMeasurement(models.Model):
    _name = 'sante_securite_gestion_bruit_measurement'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Noise Measurement'
    _order = 'measurement_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    zone_id = fields.Many2one('sante_securite_gestion_bruit_zone', string="Zone", required=True, index=True, ondelete='restrict')
    measurement_date = fields.Date(string="Measurement Date", required=True, default=fields.Date.context_today)
    lex8h_db = fields.Float(string="Daily Exposure LEX,8h (dB)", required=True, digits=(16, 1))
    peak_db = fields.Float(string="Peak Level (dB)", digits=(16, 1))
    action_level = fields.Selection([('none', 'Below Action Level'), ('lower', 'Lower Action (80 dB)'), ('upper', 'Upper Action (85 dB)'), ('limit', 'Exposure Limit (87 dB)')], string="Action Level", compute='_compute_action_level', store=True)
    hearing_protection_required = fields.Boolean(string="Hearing Protection Required", compute='_compute_hearing_protection_required', store=True)
    measured_by = fields.Many2one('res.users', string="Measured By", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.depends('lex8h_db')
    def _compute_action_level(self):
        for record in self:
            record.action_level = 'limit' if (record.lex8h_db or 0.0) >= 87 else ('upper' if (record.lex8h_db or 0.0) >= 85 else ('lower' if (record.lex8h_db or 0.0) >= 80 else 'none'))

    @api.depends('lex8h_db')
    def _compute_hearing_protection_required(self):
        for record in self:
            record.hearing_protection_required = (record.lex8h_db or 0.0) >= 85

    @api.constrains('lex8h_db')
    def _check_lex8h_db(self):
        for record in self:
            if record.lex8h_db is not None and not (0.0 <= record.lex8h_db <= 140.0):
                raise ValidationError('LEX,8h must be between 0 and 140 dB.')

    @api.constrains('peak_db')
    def _check_peak_db(self):
        for record in self:
            if (record.peak_db or 0.0) < 0 or (record.peak_db is not None and record.peak_db > 200.0):
                raise ValidationError('Peak level must be between 0 and 200 dB.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_bruit_measurement') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'validated'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

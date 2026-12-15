# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionChaineDuFroidReading(models.Model):
    _name = 'logistique_gestion_chaine_du_froid_reading'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Temperature Reading'
    _order = 'reading_datetime desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('validated', 'Validated'), ('excursion', 'Excursion')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    enclosure_id = fields.Many2one('logistique_gestion_chaine_du_froid_enclosure', string="Enclosure", required=True, index=True, ondelete='restrict')
    reading_datetime = fields.Datetime(string="Reading Date/Time", required=True, default=fields.Datetime.now)
    temperature_c = fields.Float(string="Temperature (C)", required=True, digits=(16, 2))
    is_excursion = fields.Boolean(string="Excursion", compute='_compute_is_excursion', store=True)
    corrective_action = fields.Text(string="Corrective Action")
    operator_id = fields.Many2one('res.users', string="Operator", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.depends('temperature_c', 'enclosure_id')
    def _compute_is_excursion(self):
        for record in self:
            record.is_excursion = bool(record.enclosure_id and (record.temperature_c < record.enclosure_id.target_min_c or record.temperature_c > record.enclosure_id.target_max_c))

    @api.constrains('temperature_c')
    def _check_temperature_c(self):
        for record in self:
            if record.temperature_c is not None and not (-50.0 <= record.temperature_c <= 60.0):
                raise ValidationError('Temperature must be within a realistic range (-50C to 60C).')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_chaine_du_froid_reading') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'excursion'})

    def action_done(self):
        self.write({'state': 'validated'})

    def action_reset(self):
        self.write({'state': 'draft'})

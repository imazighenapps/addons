# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionEmplacementEntrepotAudit(models.Model):
    _name = 'logistique_gestion_emplacement_entrepot_audit'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Location Audit'
    _order = 'audit_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    location_id = fields.Many2one('logistique_gestion_emplacement_entrepot_location', string="Location", required=True, index=True, ondelete='restrict')
    audit_date = fields.Date(string="Audit Date", required=True, default=fields.Date.context_today)
    counted_pallets = fields.Integer(string="Counted Pallets", required=True, default=0)
    discrepancy = fields.Integer(string="Discrepancy", compute='_compute_discrepancy', store=True)
    auditor_id = fields.Many2one('res.users', string="Auditor", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.depends('counted_pallets', 'location_id')
    def _compute_discrepancy(self):
        for record in self:
            record.discrepancy = (record.counted_pallets or 0) - (record.location_id.current_pallets or 0)

    @api.constrains('counted_pallets')
    def _check_counted_pallets(self):
        for record in self:
            if (record.counted_pallets or 0) < 0:
                raise ValidationError('Counted pallets cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_emplacement_entrepot_audit') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'done'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

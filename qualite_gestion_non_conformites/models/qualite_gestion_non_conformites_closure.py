# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionNonConformitesClosure(models.Model):
    _name = 'qualite_gestion_non_conformites_closure'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Non-Conformity Closure'
    _order = 'closure_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Pending Review'), ('done', 'Closed'), ('cancelled', 'Reopened')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    ncr_id = fields.Many2one('qualite_gestion_non_conformites_ncr', string="Non-Conformity", required=True, index=True, ondelete='cascade')
    closure_date = fields.Date(string="Closure Date", required=True, tracking=True, default=fields.Date.context_today)
    closed_by_id = fields.Many2one('res.users', string="Closed By", required=True, ondelete='restrict')
    effectiveness_verified = fields.Boolean(string="Effectiveness Verified")
    verification_method = fields.Selection([('data_check', 'Data Check'), ('re_inspection', 'Re-Inspection'), ('audit_followup', 'Audit Follow-Up'), ('customer_feedback', 'Customer Feedback')], string="Verification Method", default='re_inspection')
    residual_risk = fields.Selection([('none', 'None'), ('low', 'Low'), ('medium', 'Medium'), ('high', 'High')], string="Residual Risk", required=True, default='none')
    scrap_quantity = fields.Integer(string="Scrapped Quantity", default=0)
    rework_quantity = fields.Integer(string="Reworked Quantity", default=0)
    closure_note = fields.Text(string="Closure Note")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('residual_risk')
    def _check_residual_risk(self):
        for record in self:
            if record.residual_risk in ('medium', 'high') and not record.effectiveness_verified:
                raise ValidationError('A residual risk above low requires a verified effectiveness check.')

    @api.constrains('scrap_quantity')
    def _check_scrap_quantity(self):
        for record in self:
            if record.scrap_quantity + record.rework_quantity > record.ncr_id.quantity_affected:
                raise ValidationError('Scrapped and reworked quantities cannot exceed the affected quantity.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_non_conformites_closure') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

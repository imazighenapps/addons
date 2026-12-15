# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionNonConformitesTreatment(models.Model):
    _name = 'qualite_gestion_non_conformites_treatment'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Non-Conformity Treatment'
    _order = 'decision_date,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Planned'), ('done', 'Applied'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    ncr_id = fields.Many2one('qualite_gestion_non_conformites_ncr', string="Non-Conformity", required=True, index=True, ondelete='cascade')
    treatment_type = fields.Selection([('containment', 'Containment'), ('rework', 'Rework'), ('repair', 'Repair'), ('concession', 'Customer Concession'), ('scrap', 'Scrap'), ('supplier_return', 'Supplier Return'), ('customer_notification', 'Customer Notification')], string="Treatment Type", required=True, default='containment')
    responsible_id = fields.Many2one('res.users', string="Responsible", required=True, ondelete='restrict')
    decision_date = fields.Date(string="Decision Date", required=True, default=fields.Date.context_today)
    quantity_treated = fields.Integer(string="Quantity Treated", default=0)
    cost_amount = fields.Monetary(string="Treatment Cost", currency_field='currency_id')
    unit_cost = fields.Float(string="Unit Cost", compute='_compute_unit_cost', store=True, digits=(16, 2))
    is_concession = fields.Boolean(string="Customer Concession Required")
    customer_approval_date = fields.Date(string="Customer Approval Date")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    @api.depends('cost_amount', 'quantity_treated')
    def _compute_unit_cost(self):
        for record in self:
            record.unit_cost = round(record.cost_amount / record.quantity_treated, 2) if record.quantity_treated else 0.0

    @api.constrains('quantity_treated')
    def _check_quantity_treated(self):
        for record in self:
            if record.quantity_treated > record.ncr_id.quantity_affected:
                raise ValidationError('The treated quantity cannot exceed the affected quantity of the non-conformity.')

    @api.constrains('customer_approval_date')
    def _check_customer_approval_date(self):
        for record in self:
            if record.customer_approval_date and not record.is_concession:
                raise ValidationError('A customer approval date only applies to a customer concession.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_non_conformites_treatment') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

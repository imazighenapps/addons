# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionReclamationsClientsAction(models.Model):
    _name = 'qualite_gestion_reclamations_clients_action'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Complaint Action'
    _order = 'planned_date,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Planned'), ('done', 'Completed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    complaint_id = fields.Many2one('qualite_gestion_reclamations_clients_complaint', string="Complaint", required=True, index=True, ondelete='cascade')
    action_type = fields.Selection([('acknowledgement', 'Acknowledgement'), ('containment', 'Containment'), ('investigation', 'Investigation'), ('replacement', 'Replacement'), ('credit_note', 'Credit Note'), ('field_action', 'Field Action'), ('preventive_action', 'Preventive Action')], string="Action Type", required=True, default='acknowledgement')
    responsible_id = fields.Many2one('res.users', string="Responsible", required=True, ondelete='restrict')
    planned_date = fields.Date(string="Planned Date", required=True)
    completed_date = fields.Date(string="Completion Date", tracking=True)
    cost_amount = fields.Monetary(string="Action Cost", currency_field='currency_id')
    customer_visible = fields.Boolean(string="Communicated to Customer")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    @api.constrains('cost_amount')
    def _check_cost_amount(self):
        for record in self:
            if record.action_type == 'credit_note' and record.cost_amount <= 0:
                raise ValidationError('A credit note action must carry a positive amount.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_reclamations_clients_action') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

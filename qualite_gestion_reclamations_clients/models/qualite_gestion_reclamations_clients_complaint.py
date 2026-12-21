# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionReclamationsClientsComplaint(models.Model):
    _name = 'qualite_gestion_reclamations_clients_complaint'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Customer Complaint'
    _order = 'complaint_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Acknowledged'), ('done', 'Resolved'), ('cancelled', 'Closed Without Action')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    partner_id = fields.Many2one('res.partner', string="Customer", required=True, index=True, tracking=True, ondelete='restrict')
    complaint_date = fields.Date(string="Complaint Date", required=True, default=fields.Date.context_today)
    response_due_date = fields.Date(string="Contractual Response Date", tracking=True)
    response_date = fields.Date(string="Actual Response Date", tracking=True)
    complaint_type = fields.Selection([('product_defect', 'Product Defect'), ('delivery_delay', 'Delivery Delay'), ('wrong_quantity', 'Wrong Quantity'), ('packaging_damage', 'Packaging Damage'), ('documentation_error', 'Documentation Error'), ('safety_issue', 'Safety Issue'), ('service_quality', 'Service Quality')], string="Complaint Type", required=True, default='product_defect')
    severity = fields.Selection([('critical', 'Critical'), ('major', 'Major'), ('minor', 'Minor'), ('cosmetic', 'Cosmetic')], string="Severity", required=True, default='minor')
    product_reference = fields.Char(string="Item Reference", index=True, size=64)
    lot_reference = fields.Char(string="Lot / Serial Number", index=True, size=64)
    response_time_days = fields.Integer(string="Response Time (Days)", help="Working calendar days between the complaint and the actual response.", compute='_compute_response_time_days', store=True)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Complaint Handler", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('complaint_date', 'response_date')
    def _compute_response_time_days(self):
        for record in self:
            record.response_time_days = (record.response_date - record.complaint_date).days if (record.response_date and record.complaint_date) else 0

    @api.constrains('response_due_date')
    def _check_response_due_date(self):
        for record in self:
            if record.response_due_date and record.complaint_date and record.response_due_date < record.complaint_date:
                raise ValidationError('The contractual response date cannot precede the complaint date.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_reclamations_clients_complaint') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

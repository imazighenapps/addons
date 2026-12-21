# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionNonConformitesNcr(models.Model):
    _name = 'qualite_gestion_non_conformites_ncr'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Non-Conformity'
    _order = 'detection_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Open'), ('done', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    detection_source = fields.Selection([('incoming_inspection', 'Incoming Inspection'), ('in_process_control', 'In-Process Control'), ('final_inspection', 'Final Inspection'), ('customer_complaint', 'Customer Complaint'), ('internal_audit', 'Internal Audit'), ('supplier_audit', 'Supplier Audit'), ('field_return', 'Field Return'), ('storage_check', 'Storage Check')], string="Detection Point", required=True, default='incoming_inspection')
    detection_date = fields.Date(string="Detection Date", required=True, tracking=True, default=fields.Date.context_today)
    severity = fields.Selection([('critical', 'Critical'), ('major', 'Major'), ('minor', 'Minor'), ('cosmetic', 'Cosmetic')], string="Severity", required=True, tracking=True, default='minor')
    product_reference = fields.Char(string="Item Reference", required=True, index=True, size=64)
    lot_reference = fields.Char(string="Lot / Serial Number", index=True, size=64)
    quantity_affected = fields.Integer(string="Affected Quantity", required=True, default=0)
    description = fields.Text(string="Non-Conformity Description", required=True)
    disposition = fields.Selection([('use_as_is', 'Use As Is'), ('rework', 'Rework'), ('repair', 'Repair'), ('scrap', 'Scrap'), ('return_to_supplier', 'Return to Supplier'), ('sort_and_reinspect', 'Sort and Re-Inspect'), ('reclassify', 'Reclassify')], string="Disposition", tracking=True, default='sort_and_reinspect')
    cost_of_poor_quality = fields.Monetary(string="Cost of Poor Quality", currency_field='currency_id')
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Quality Engineer", default=lambda self: self.env.user, ondelete='set null')
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    @api.constrains('quantity_affected')
    def _check_quantity_affected(self):
        for record in self:
            if record.quantity_affected < 0:
                raise ValidationError('The affected quantity cannot be negative.')

    @api.constrains('cost_of_poor_quality')
    def _check_cost_of_poor_quality(self):
        for record in self:
            if record.cost_of_poor_quality < 0:
                raise ValidationError('The cost of poor quality cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_non_conformites_ncr') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

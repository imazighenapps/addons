# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LogistiqueGestionSlottingRelocation(models.Model):
    _name = 'logistique_gestion_slotting_relocation'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Relocation Task'
    _order = 'planned_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('planned', 'Planned'), ('done', 'Done'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    item_id = fields.Many2one('logistique_gestion_slotting_item', string="Item", required=True, index=True, ondelete='restrict')
    from_location = fields.Char(string="From Location", required=True)
    to_location = fields.Char(string="To Location", required=True)
    planned_date = fields.Date(string="Planned Date", required=True)
    reason = fields.Selection([('abc', 'ABC Reclassification'), ('seasonality', 'Seasonality'), ('congestion', 'Congestion'), ('new_product', 'New Product')], string="Reason", required=True)
    completed = fields.Boolean(string="Completed")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('from_location')
    def _check_from_location(self):
        for record in self:
            if record.from_location == record.to_location:
                raise ValidationError('Source and destination locations must be different.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'logistique_gestion_slotting_relocation') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'planned'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

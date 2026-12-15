# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionEchantillonnageSample(models.Model):
    _name = 'qualite_gestion_echantillonnage_sample'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Sample Withdrawal'
    _order = 'withdrawal_datetime desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Withdrawn'), ('done', 'Analysed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    lot_id = fields.Many2one('qualite_gestion_echantillonnage_lot', string="Lot", required=True, index=True, ondelete='cascade')
    withdrawal_datetime = fields.Datetime(string="Withdrawal Date", required=True, default=fields.Datetime.now)
    sampler_id = fields.Many2one('res.users', string="Sampled By", required=True, ondelete='restrict')
    quantity = fields.Integer(string="Withdrawn Quantity", required=True, default=1)
    location = fields.Char(string="Storage Location", size=64)
    container_reference = fields.Char(string="Sample Container", help="Identifier of the bag, box or jar holding the sample.", size=32)
    result = fields.Selection([('pending', 'Pending'), ('conform', 'Conforming'), ('nonconforming', 'Non-Conforming')], string="Sample Result", default='pending')
    defect_description = fields.Text(string="Defect Description")
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('quantity')
    def _check_quantity(self):
        for record in self:
            if record.quantity < 1:
                raise ValidationError('The withdrawn quantity must be at least one unit.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_echantillonnage_sample') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

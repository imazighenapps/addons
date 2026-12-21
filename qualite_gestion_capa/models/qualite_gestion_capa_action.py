# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionCapaAction(models.Model):
    _name = 'qualite_gestion_capa_action'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'CAPA Action'
    _order = 'planned_date,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'In Progress'), ('done', 'Completed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    capa_id = fields.Many2one('qualite_gestion_capa_capa', string="CAPA", required=True, index=True, ondelete='cascade')
    action_type = fields.Selection([('immediate', 'Immediate Containment'), ('corrective', 'Corrective Action'), ('preventive', 'Preventive Action')], string="Action Type", required=True, default='corrective')
    description = fields.Char(string="Action", required=True, tracking=True, size=128)
    responsible_id = fields.Many2one('res.users', string="Responsible", required=True, ondelete='restrict')
    planned_date = fields.Date(string="Planned Date", required=True)
    completed_date = fields.Date(string="Completion Date", tracking=True)
    progress = fields.Integer(string="Progress (%)", default=0)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Followed By", default=lambda self: self.env.user, ondelete='set null')

    @api.constrains('completed_date')
    def _check_completed_date(self):
        for record in self:
            if record.completed_date and record.progress != 100:
                raise ValidationError('A completed action must be set to 100 percent progress.')

    @api.constrains('progress')
    def _check_progress(self):
        for record in self:
            if record.progress < 0 or record.progress > 100:
                raise ValidationError('Progress must be between 0 and 100 percent.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_capa_action') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

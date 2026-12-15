# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class QualiteGestionReclamationsClientsSatisfaction(models.Model):
    _name = 'qualite_gestion_reclamations_clients_satisfaction'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Complaint Satisfaction Survey'
    _order = 'survey_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Sent'), ('done', 'Received'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    complaint_id = fields.Many2one('qualite_gestion_reclamations_clients_complaint', string="Complaint", required=True, index=True, ondelete='cascade')
    survey_date = fields.Date(string="Survey Date", required=True, default=fields.Date.context_today)
    rating = fields.Integer(string="Overall Rating (1-5)", required=True, default=5)
    response_speed_rating = fields.Integer(string="Response Speed Rating (1-5)", default=5)
    resolution_quality_rating = fields.Integer(string="Resolution Quality Rating (1-5)", default=5)
    comment = fields.Text(string="Customer Comment")
    escalated = fields.Boolean(string="Escalated to Management")
    average_score = fields.Float(string="Average Score", compute='_compute_average_score', store=True, digits=(16, 1))
    is_negative = fields.Boolean(string="Negative Feedback", compute='_compute_is_negative', store=True)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='cascade')
    user_id = fields.Many2one('res.users', string="Record Owner", default=lambda self: self.env.user, ondelete='set null')

    @api.depends('rating', 'response_speed_rating', 'resolution_quality_rating')
    def _compute_average_score(self):
        for record in self:
            record.average_score = round((record.rating + record.response_speed_rating + record.resolution_quality_rating) / 3.0, 1)

    @api.depends('average_score')
    def _compute_is_negative(self):
        for record in self:
            record.is_negative = record.average_score < 3.0

    @api.constrains('rating')
    def _check_rating(self):
        for record in self:
            if record.rating < 1 or record.rating > 5:
                raise ValidationError('The overall rating must be between 1 and 5.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'qualite_gestion_reclamations_clients_satisfaction') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

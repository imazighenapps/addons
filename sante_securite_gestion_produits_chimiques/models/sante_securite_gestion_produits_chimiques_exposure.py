# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionProduitsChimiquesExposure(models.Model):
    _name = 'sante_securite_gestion_produits_chimiques_exposure'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Exposure Record'
    _order = 'assessment_date desc,  name'

    state = fields.Selection([('draft', 'Draft'), ('assessed', 'Assessed'), ('controlled', 'Controlled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    product_id = fields.Many2one('sante_securite_gestion_produits_chimiques_product', string="Chemical Product", required=True, index=True, ondelete='restrict')
    assessment_date = fields.Date(string="Assessment Date", required=True, default=fields.Date.context_today)
    workstation = fields.Char(string="Workstation", required=True)
    exposure_route = fields.Selection([('inhalation', 'Inhalation'), ('skin', 'Skin Contact'), ('ingestion', 'Ingestion'), ('eye', 'Eye Contact')], string="Exposure Route", required=True)
    ppe_required = fields.Text(string="Required PPE")
    risk_level = fields.Selection([('low', 'Low'), ('medium', 'Medium'), ('high', 'High')], string="Risk Level", required=True)
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('workstation')
    def _check_workstation(self):
        for record in self:
            if record.workstation is not None and len(record.workstation.strip()) < 2:
                raise ValidationError('Workstation must be at least 2 characters.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_produits_chimiques_exposure') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'assessed'})

    def action_done(self):
        self.write({'state': 'controlled'})

    def action_reset(self):
        self.write({'state': 'draft'})

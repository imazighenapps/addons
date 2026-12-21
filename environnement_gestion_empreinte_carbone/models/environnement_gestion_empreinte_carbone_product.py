# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EnvironnementGestionEmpreinteCarboneProduct(models.Model):
    _name = 'environnement_gestion_empreinte_carbone_product'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Product Footprint'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('closed', 'Closed'), ('cancelled', 'Cancelled')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    product_name = fields.Char(string="Product Name", required=True, tracking=True)
    functional_unit = fields.Char(string="Functional Unit", required=True, help="Example: 1 kg of product, 1 unit, 1 km.")
    lifecycle_scope = fields.Selection([('cradle_to_gate', 'Cradle-to-Gate'), ('cradle_to_grave', 'Cradle-to-Grave'), ('gate_to_gate', 'Gate-to-Gate')], string="Lifecycle Scope", required=True)
    total_co2e_kg = fields.Float(string="Total CO2e (kg)", compute='_compute_total_co2e_kg', store=True, digits=(16, 3))
    line_ids = fields.One2many('environnement_gestion_empreinte_carbone_line', 'product_id', string="Emission Lines")
    responsible_id = fields.Many2one('res.users', string="Responsible", default=lambda self: self.env.user, ondelete='set null')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.depends('line_ids.co2e_kg')
    def _compute_total_co2e_kg(self):
        for record in self:
            record.total_co2e_kg = sum(record.line_ids.mapped('co2e_kg'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'environnement_gestion_empreinte_carbone_product') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'active'})

    def action_done(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'draft'})

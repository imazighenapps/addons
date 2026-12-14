# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SanteSecuriteGestionProduitsChimiquesProduct(models.Model):
    _name = 'sante_securite_gestion_produits_chimiques_product'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Chemical Product'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('approved', 'Approved'), ('phased_out', 'Phased Out')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    product_name = fields.Char(string="Product Name", required=True, tracking=True)
    cas_number = fields.Char(string="CAS Number")
    manufacturer = fields.Char(string="Manufacturer")
    hazard_class = fields.Selection([('flammable', 'Flammable'), ('corrosive', 'Corrosive'), ('toxic', 'Toxic'), ('oxidizer', 'Oxidizer'), ('irritant', 'Irritant'), ('environmental', 'Environmental Hazard')], string="Hazard Class", required=True)
    ghs_pictograms = fields.Char(string="GHS Pictograms", help="Comma-separated codes, e.g. GHS02,GHS07.")
    sds_available = fields.Boolean(string="SDS Available", default=True)
    sds_date = fields.Date(string="SDS Date")
    storage_location = fields.Char(string="Storage Location", required=True)
    quantity_l = fields.Float(string="Quantity (L/kg)", digits=(16, 2))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)

    @api.constrains('quantity_l')
    def _check_quantity_l(self):
        for record in self:
            if (record.quantity_l or 0.0) < 0:
                raise ValidationError('Quantity cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'sante_securite_gestion_produits_chimiques_product') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'phased_out'})

    def action_done(self):
        self.write({'state': 'approved'})

    def action_reset(self):
        self.write({'state': 'draft'})

# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MaintenanceGestionParcMachineMachine(models.Model):
    _name = 'maintenance_gestion_parc_machine_machine'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Machine'
    _order = 'name'

    state = fields.Selection([('draft', 'Draft'), ('running', 'Running'), ('stopped', 'Stopped'), ('scrapped', 'Scrapped')], string='Status', default='draft', tracking=True, copy=False)

    name = fields.Char(string="Reference", required=True, readonly=True, default='New')
    machine_name = fields.Char(string="Machine Name", required=True, tracking=True)
    serial_number = fields.Char(string="Serial Number")
    manufacturer = fields.Char(string="Manufacturer")
    location = fields.Char(string="Location")
    commissioning_date = fields.Date(string="Commissioning Date")
    criticality = fields.Selection([('low', 'Low'), ('medium', 'Medium'), ('high', 'High'), ('critical', 'Critical')], string="Criticality", required=True)
    expected_mtbf_hours = fields.Float(string="Expected MTBF (hours)", digits=(16, 1))
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company, ondelete='set null')
    active = fields.Boolean(string="Active", default=True)
    notes = fields.Text(string="Notes")

    @api.constrains('expected_mtbf_hours')
    def _check_expected_mtbf_hours(self):
        for record in self:
            if (record.expected_mtbf_hours or 0.0) < 0:
                raise ValidationError('Expected MTBF cannot be negative.')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'maintenance_gestion_parc_machine_machine') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'running'})

    def action_done(self):
        self.write({'state': 'scrapped'})

    def action_reset(self):
        self.write({'state': 'draft'})

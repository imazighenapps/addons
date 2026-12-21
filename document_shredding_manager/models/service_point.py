# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ShredServicePoint(models.Model):
    _name = "shred.service.point"
    _description = "Client Service Point"
    _order = "name, id"
    _check_company_auto = True

    name = fields.Char(string="Site Name", required=True, tracking=True)
    partner_id = fields.Many2one(
        "res.partner", string="Client", required=True,
        ondelete="restrict", check_company=True, tracking=True)
    address = fields.Char(string="Address")
    contact_name = fields.Char(string="Contact Name")
    contact_phone = fields.Char(string="Contact Phone")
    access_notes = fields.Text(string="Access Notes")
    frequency = fields.Selection(
        [("weekly", "Weekly"), ("biweekly", "Biweekly"),
         ("monthly", "Monthly")],
        string="Collection Frequency", default="weekly", required=True)
    weekday = fields.Integer(
        string="Collection Weekday", default=0,
        help="0 = Monday, 1 = Tuesday, ..., 6 = Sunday. "
             "Weekly collections only.")
    day_of_month = fields.Integer(
        string="Day of Month", default=1,
        help="Day of the month for monthly collections.")
    seal_required = fields.Boolean(string="Seal Required", default=True)
    active = fields.Boolean(string="Active", default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        index=True)

    @api.constrains("weekday", "day_of_month")
    def _check_schedule_values(self):
        for point in self:
            if point.weekday is not False and not 0 <= point.weekday <= 6:
                raise ValidationError(_(
                    "The collection weekday must be between 0 and 6."))
            if point.day_of_month and not 1 <= point.day_of_month <= 31:
                raise ValidationError(_(
                    "The day of the month must be between 1 and 31."))

# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class VenueSpace(models.Model):
    _name = "venue.space"
    _description = "Event Space"
    _order = "sequence, name"
    _rec_name = "name"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    code = fields.Char(help="Short code shown in the diary")
    area_sqm = fields.Float(string="Area (m²)")
    capacity_banquet = fields.Integer(string="Capacity - banquet")
    capacity_theatre = fields.Integer(string="Capacity - theatre")
    capacity_cocktail = fields.Integer(string="Capacity - cocktail")
    capacity_classroom = fields.Integer(string="Capacity - classroom")
    day_rate = fields.Monetary(string="Day rate", currency_field="currency_id")
    weekend_rate = fields.Monetary(
        string="Weekend rate", currency_field="currency_id",
        help="If empty, the day rate applies on weekends too.")
    included_tables = fields.Integer(string="Tables included", default=0)
    included_chairs = fields.Integer(string="Chairs included", default=0)
    access_info = fields.Char(
        string="Access info", help="Access times, parking, service entrance...")
    photo_ids = fields.Many2many(
        "ir.attachment", string="Photos",
        relation="venue_space_photo_rel", column1="space_id",
        column2="attachment_id")
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    notes = fields.Text()
    active = fields.Boolean(default=True)

    def action_open_bookings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Bookings"),
            "res_model": "venue.booking",
            "view_mode": "list,form,calendar",
            "domain": [("space_ids", "in", [self.id])],
            "context": {"default_space_ids": [(6, 0, [self.id])]},
        }

    @api.constrains("capacity_banquet", "capacity_theatre",
                    "capacity_cocktail", "capacity_classroom")
    def _check_capacities(self):
        for space in self:
            for capacity in (space.capacity_banquet, space.capacity_theatre,
                             space.capacity_cocktail, space.capacity_classroom):
                if capacity is not None and capacity < 0:
                    raise ValidationError(_("Capacities cannot be negative."))

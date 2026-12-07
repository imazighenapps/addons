# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class GarageVehicle(models.Model):
    _name = "garage.vehicle"
    _description = "Vehicle"
    _order = "plate"
    _rec_name = "plate"

    plate = fields.Char(required=True, index=True)
    vin = fields.Char(string="VIN / Chassis")
    make = fields.Char(required=True)
    model = fields.Char(required=True)
    year = fields.Integer()
    color = fields.Char()
    fuel = fields.Selection(
        [("petrol", "Petrol"), ("diesel", "Diesel"), ("hybrid", "Hybrid"),
         ("electric", "Electric"), ("lpg", "LPG")],
        default="petrol", required=True)
    transmission = fields.Selection(
        [("manual", "Manual"), ("automatic", "Automatic")],
        default="manual")
    mileage = fields.Integer(string="Current Mileage (km)")
    customer_id = fields.Many2one(
        "res.partner", string="Owner", required=True,
        domain="[('customer_rank', '>', 0)]")
    insurance_company = fields.Char()
    insurance_policy = fields.Char()
    insurance_expiry = fields.Date()
    registration_date = fields.Date(string="First Registration")
    notes = fields.Text()
    order_ids = fields.One2many(
        "garage.repair.order", "vehicle_id", string="Repair Orders")
    order_count = fields.Integer(compute="_compute_order_count", compute_sudo=True)
    last_order_date = fields.Datetime(
        compute="_compute_order_count", store=True, compute_sudo=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("plate_company_uniq", "unique(plate, company_id)",
         "A vehicle with this plate already exists for this company."),
    ]

    @api.depends("order_ids")
    def _compute_order_count(self):
        for vehicle in self:
            orders = vehicle.order_ids
            vehicle.order_count = len(orders)
            dates = orders.mapped("date_checkin")
            vehicle.last_order_date = max(dates) if dates else False

    @api.constrains("year")
    def _check_year(self):
        current = fields.Date.context_today(self).year
        for vehicle in self:
            if vehicle.year and (vehicle.year < 1900 or vehicle.year > current + 1):
                raise ValidationError(_("The vehicle year is not plausible."))

    def name_get(self):
        return [(vehicle.id, "%s - %s %s" % (
            vehicle.plate, vehicle.make or "", vehicle.model or ""))
            for vehicle in self]

    def action_open_orders(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Repair Orders"),
            "res_model": "garage.repair.order",
            "view_mode": "list,form",
            "domain": [("vehicle_id", "=", self.id)],
            "context": {"default_vehicle_id": self.id},
        }


class GarageServiceType(models.Model):
    _name = "garage.service.type"
    _description = "Workshop Service"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    duration_minutes = fields.Integer(default=60)
    default_price = fields.Float(string="Default Price")
    description = fields.Text(translate=True)
    active = fields.Boolean(default=True)


class GarageChecklistItem(models.Model):
    _name = "garage.checklist.item"
    _description = "Multipoint Inspection Item"
    _order = "category, sequence, name"

    name = fields.Char(required=True, translate=True)
    category = fields.Selection(
        [("exterior", "Exterior"), ("interior", "Interior"),
         ("engine", "Engine bay"), ("brakes", "Brakes and tyres"),
         ("electrics", "Electrics"), ("safety", "Safety")],
        default="exterior", required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)


class GarageBay(models.Model):
    _name = "garage.bay"
    _description = "Workshop Bay"
    _order = "sequence, name"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

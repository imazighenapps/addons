# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class CamperVehicle(models.Model):
    _name = "camper.vehicle"
    _description = "Camper Vehicle"
    _order = "plate"
    _rec_name = "plate"

    plate = fields.Char(required=True, index=True)
    make = fields.Char(required=True)
    model = fields.Char(required=True)
    year = fields.Integer()
    layout = fields.Char(string="Layout", help="e.g. Alcove 6 berths, Panel van 4 berths")
    berths = fields.Integer(string="Berths", default=4)
    belted_seats = fields.Integer(string="Belted seats", default=4)
    mileage = fields.Integer(string="Current Mileage (km)")
    fuel = fields.Selection(
        [("petrol", "Petrol"), ("diesel", "Diesel"), ("hybrid", "Hybrid"),
         ("electric", "Electric"), ("lpg", "LPG")],
        default="diesel", required=True)
    gearbox = fields.Selection(
        [("manual", "Manual"), ("automatic", "Automatic")],
        default="manual")
    fresh_water_capacity = fields.Integer(string="Fresh water (L)")
    grey_water_capacity = fields.Integer(string="Grey water (L)")
    gas_bottles = fields.Integer(string="Gas bottles", default=2)
    equipment = fields.Text(help="Included equipment: bike rack, awning, solar panel, bedding...")
    daily_rate = fields.Monetary(string="Daily Rate", currency_field="currency_id")
    weekly_rate = fields.Monetary(string="Weekly Rate", currency_field="currency_id")
    insurance_expiry = fields.Date(string="Insurance Expiry")
    technical_expiry = fields.Date(string="Technical Inspection Expiry")
    next_maintenance_date = fields.Date(string="Next Maintenance (date)")
    next_maintenance_km = fields.Integer(string="Next Maintenance (km)")
    status = fields.Selection(
        [("available", "Available"), ("rented", "Rented"),
         ("cleaning", "Cleaning"), ("maintenance", "Maintenance"),
         ("out_of_service", "Out of service")],
        default="available", required=True, tracking=True)
    owner_id = fields.Many2one(
        "res.partner", string="Owner (if not company fleet)")
    rental_ids = fields.One2many(
        "camper.rental", "vehicle_id", string="Rentals")
    rental_count = fields.Integer(compute="_compute_rental_count")
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    notes = fields.Text()
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("plate_company_uniq", "unique(plate, company_id)",
         "A vehicle with this plate already exists for this company."),
    ]

    @api.depends("rental_ids")
    def _compute_rental_count(self):
        for vehicle in self:
            vehicle.rental_count = len(vehicle.rental_ids)

    @api.constrains("year")
    def _check_year(self):
        current = fields.Date.context_today(self).year
        for vehicle in self:
            if vehicle.year and (vehicle.year < 1990 or vehicle.year > current + 1):
                raise ValidationError(_("The vehicle year is not plausible."))

    def name_get(self):
        return [(vehicle.id, "%s - %s %s" % (
            vehicle.plate, vehicle.make or "", vehicle.model or ""))
            for vehicle in self]

    def action_open_rentals(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Rentals"),
            "res_model": "camper.rental",
            "view_mode": "list,form",
            "domain": [("vehicle_id", "=", self.id)],
            "context": {"default_vehicle_id": self.id},
        }

    def action_mark_available(self):
        for vehicle in self:
            vehicle.status = "available"
        return True

    def action_mark_maintenance(self):
        for vehicle in self:
            vehicle.status = "maintenance"
        return True


class CamperChecklistItem(models.Model):
    _name = "camper.checklist.item"
    _description = "Handover Inventory Item"
    _order = "category, sequence, name"

    name = fields.Char(required=True, translate=True)
    category = fields.Selection(
        [("exterior", "Exterior"), ("habitation", "Habitation"),
         ("interior", "Interior"), ("documents", "Documents")],
        default="exterior", required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

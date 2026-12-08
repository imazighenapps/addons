# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class CharterVehicle(models.Model):
    _name = "charter.vehicle"
    _description = "Charter Vehicle"
    _order = "plate"
    _rec_name = "plate"

    plate = fields.Char(required=True, index=True)
    make = fields.Char(required=True)
    model = fields.Char(required=True)
    year = fields.Integer()
    vehicle_type = fields.Selection(
        [("coach", "Coach"), ("minibus", "Minibus"), ("midi", "Midi coach")],
        default="coach", required=True)
    seats = fields.Integer(string="Passenger seats", required=True, default=50)
    mileage = fields.Integer(string="Current mileage (km)")
    fuel = fields.Selection(
        [("diesel", "Diesel"), ("petrol", "Petrol"), ("hybrid", "Hybrid"),
         ("electric", "Electric")],
        default="diesel", required=True)
    amenities = fields.Char(
        string="Amenities", help="Air conditioning, WC, wifi, tables...")
    rate_per_km = fields.Float(
        string="Rate per km", default=1.4,
        help="Default price per kilometre used in trip estimates.")
    rate_per_hour = fields.Float(
        string="Rate per hour", default=45.0,
        help="Default price per service hour used in trip estimates.")
    insurance_expiry = fields.Date(string="Insurance expiry")
    inspection_expiry = fields.Date(string="Technical inspection expiry")
    tachograph_expiry = fields.Date(string="Tachograph calibration expiry")
    status = fields.Selection(
        [("available", "Available"), ("on_trip", "On trip"),
         ("maintenance", "Maintenance"), ("out_of_service", "Out of service")],
        default="available", required=True, tracking=True)
    trip_ids = fields.One2many(
        "charter.trip", "vehicle_id", string="Trips")
    trip_count = fields.Integer(compute="_compute_trip_count")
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

    @api.depends("trip_ids")
    def _compute_trip_count(self):
        for vehicle in self:
            vehicle.trip_count = len(vehicle.trip_ids)

    @api.constrains("year")
    def _check_year(self):
        current = fields.Date.context_today(self).year
        for vehicle in self:
            if vehicle.year and (vehicle.year < 1990 or vehicle.year > current + 1):
                raise ValidationError(_("The vehicle year is not plausible."))

    @api.constrains("seats")
    def _check_seats(self):
        for vehicle in self:
            if vehicle.seats is not None and vehicle.seats < 1:
                raise ValidationError(_("A vehicle needs at least one seat."))

    def name_get(self):
        return [(vehicle.id, "%s - %s %s (%s seats)" % (
            vehicle.plate, vehicle.make or "", vehicle.model or "",
            vehicle.seats or 0)) for vehicle in self]

    def action_open_trips(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Trips"),
            "res_model": "charter.trip",
            "view_mode": "list,form,calendar",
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


class CharterDriver(models.Model):
    _name = "charter.driver"
    _description = "Charter Driver"
    _order = "name"

    name = fields.Char(
        related="partner_id.name", store=True, readonly=True)
    partner_id = fields.Many2one(
        "res.partner", string="Driver (contact)", required=True,
        ondelete="restrict")
    licence_number = fields.Char(string="Licence number")
    licence_category = fields.Selection(
        [("d", "D - Bus"), ("de", "D+E - Bus + trailer")],
        default="d", required=True, string="Licence category")
    licence_expiry = fields.Date(string="Licence expiry", required=True)
    licence_valid = fields.Boolean(
        compute="_compute_valid", string="Licence valid")
    phone = fields.Char(related="partner_id.phone", store=True, readonly=True)
    email = fields.Char(related="partner_id.email", store=True, readonly=True)
    trip_ids = fields.One2many(
        "charter.trip", "driver_id", string="Trips")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    notes = fields.Text()
    active = fields.Boolean(default=True)

    @api.depends("licence_expiry")
    def _compute_valid(self):
        today = fields.Date.context_today(self)
        for driver in self:
            driver.licence_valid = bool(
                driver.licence_expiry and driver.licence_expiry >= today)

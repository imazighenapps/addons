# -*- coding: utf-8 -*-
import calendar
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def period_bounds(period):
    """Return (period_start, period_end) dates for a 'YYYY-MM' period."""
    year, month = [int(part) for part in period.split("-")]
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    return start, end


def period_of(day):
    """Return the 'YYYY-MM' period string of a date."""
    return day.strftime("%Y-%m")


def previous_period(day):
    """Return the period string of the month before ``day``'s month."""
    first_of_month = day.replace(day=1)
    previous_month_last = first_of_month.fromordinal(
        first_of_month.toordinal() - 1)
    return period_of(previous_month_last)


class PrintDevice(models.Model):
    _name = "print.device"
    _description = "Print Device"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "serial_number, name"

    name = fields.Char(string=_("Name"), required=True, tracking=True)
    serial_number = fields.Char(string=_("Serial Number"), required=True,
                                tracking=True)
    brand = fields.Char(string=_("Brand"))
    model = fields.Char(string=_("Model"))
    brand_model = fields.Char(string=_("Brand / Model"),
                              compute="_compute_brand_model", store=True)
    site_id = fields.Many2one(
        "print.site", string=_("Site"), required=True, ondelete="restrict",
        index=True, tracking=True)
    partner_id = fields.Many2one(
        "res.partner", string=_("Partner"), related="site_id.partner_id",
        store=True, readonly=True)
    location_in_site = fields.Char(string=_("Location in Site"))
    status = fields.Selection(
        [("active", _("Active")),
         ("repair", _("Under Repair")),
         ("retired", _("Retired"))],
        string=_("Status"), required=True, default="active", index=True,
        tracking=True)
    initial_index_bw = fields.Integer(
        string=_("Initial Index B&W"), required=True, default=0,
        help=_("Counter value at installation; basis of the first reading."))
    initial_index_color = fields.Integer(
        string=_("Initial Index Color"), required=True, default=0,
        help=_("Counter value at installation; basis of the first reading."))
    counter_bw_current = fields.Integer(
        string=_("Current Counter B&W"), required=True, default=0,
        help=_("Latest B&W index (or the initial index when no reading)."))
    counter_color_current = fields.Integer(
        string=_("Current Counter Color"), required=True, default=0,
        help=_("Latest colour index (or the initial index when no reading)."))
    last_reading_id = fields.Many2one(
        "print.meter.reading", string=_("Last Reading"), ondelete="set null",
        readonly=True)
    last_reading_date = fields.Date(string=_("Last Reading Date"),
                                    readonly=True)
    reading_ids = fields.One2many("print.meter.reading", "device_id",
                                  string=_("Meter Readings"))
    contract_ids = fields.One2many("print.contract", "device_id",
                                   string=_("Contracts"))
    visit_ids = fields.One2many("print.service.visit", "device_id",
                                string=_("Service Visits"))
    anomaly_threshold_pages = fields.Integer(
        string=_("Anomaly Threshold (pages)"), required=True, default=0,
        help=_("Page jump above which a reading is flagged. "
               "0 means the global configuration parameter applies."))
    installed_date = fields.Date(string=_("Installed Date"))
    notes = fields.Text(string=_("Notes"))
    company_id = fields.Many2one(
        "res.company", string=_("Company"), required=True,
        default=lambda self: self.env.company, index=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("print_device_serial_company_unique",
         "UNIQUE(serial_number, company_id)",
         _("A device with this serial number already exists in this "
           "company.")),
        ("print_device_indexes_non_negative",
         "CHECK(initial_index_bw >= 0 AND initial_index_color >= 0 "
         "AND anomaly_threshold_pages >= 0)",
         _("Indexes and the anomaly threshold cannot be negative.")),
    ]

    @api.depends("brand", "model")
    def _compute_brand_model(self):
        for device in self:
            device.brand_model = "%s %s" % (
                device.brand or "", device.model or "")
            device.brand_model = device.brand_model.strip()

    @api.constrains("serial_number", "company_id")
    def _check_serial_unique(self):
        for device in self:
            if not device.serial_number:
                continue
            others = self.search([
                ("serial_number", "=", device.serial_number),
                ("company_id", "=", device.company_id.id),
                ("id", "!=", device.id),
            ], limit=1)
            if others:
                raise ValidationError(_(
                    "A device with serial number %s already exists in "
                    "this company.") % device.serial_number)

    @api.constrains("company_id", "site_id")
    def _check_company_site(self):
        for device in self:
            if device.site_id and \
                    device.company_id != device.site_id.company_id:
                raise ValidationError(_(
                    "The site of device \"%s\" belongs to another company.")
                    % (device.serial_number or device.name))

    @api.constrains("initial_index_bw", "initial_index_color")
    def _check_initial_indexes(self):
        Reading = self.env["print.meter.reading"]
        for device in self:
            first = Reading.search(
                [("device_id", "=", device.id)],
                order="reading_date asc, id asc", limit=1)
            if not first:
                continue
            if first.index_bw < device.initial_index_bw or \
                    first.index_color < device.initial_index_color:
                raise ValidationError(_(
                    "The initial indexes of device \"%s\" cannot exceed the "
                    "first reading (%s / %s).")
                    % (device.serial_number, first.index_bw,
                       first.index_color))

    @api.model_create_multi
    def create(self, vals_list):
        devices = super().create(vals_list)
        devices._recompute_chain()
        return devices

    def write(self, vals):
        result = super().write(vals)
        if {"initial_index_bw", "initial_index_color"} & set(vals):
            self._recompute_chain()
        return result

    @api.model
    def _get_due_devices(self, period, site=None, company=None):
        """Devices owing a reading on ``period`` (specification §6.1).

        A machine owes a reading when it is not retired and an active
        contract overlaps the period. The overlap is tested on contracts
        first, because several conditions on the same One2many in one
        domain would not guarantee they apply to the same contract.
        """
        period_start, period_end = period_bounds(period)
        domain = [
            ("state", "=", "active"),
            ("start_date", "<=", period_end),
            "|", ("end_date", "=", False), ("end_date", ">=", period_start),
        ]
        if site:
            domain.append(("site_id", "=", site.id))
        if company:
            domain.append(("company_id", "=", company.id))
        contracts = self.env["print.contract"].search(domain)
        devices = contracts.mapped("device_id").filtered(
            lambda device: device.status != "retired")
        return devices.sorted("serial_number")

    def _recompute_chain(self):
        """Rebuild previous-reading links and current counters (spec §5.2).

        Batch-safe: every reading of every device of ``self`` is loaded
        once, then previous index fields are rewritten where they changed;
        pages and amounts follow through their stored computes.
        """
        if not self:
            return
        Reading = self.env["print.meter.reading"]
        readings = Reading.search(
            [("device_id", "in", self.ids)],
            order="reading_date asc, id asc")
        grouped = readings.grouped("device_id")
        for device in self:
            device_readings = grouped.get(device, Reading.browse())
            previous = Reading.browse()
            previous_bw = device.initial_index_bw
            previous_color = device.initial_index_color
            for reading in device_readings:
                values = {
                    "previous_reading_id": previous.id or False,
                    "previous_index_bw": previous_bw,
                    "previous_index_color": previous_color,
                }
                changed = {}
                for key, value in values.items():
                    current = reading[key]
                    if key == "previous_reading_id":
                        current = current.id or False
                    if current != value:
                        changed[key] = value
                if changed:
                    reading.write(changed)
                previous = reading
                previous_bw = reading.index_bw
                previous_color = reading.index_color
            if device_readings:
                last = device_readings[-1]
                counter_values = {
                    "counter_bw_current": last.index_bw,
                    "counter_color_current": last.index_color,
                    "last_reading_id": last.id,
                    "last_reading_date": last.reading_date,
                }
            else:
                counter_values = {
                    "counter_bw_current": device.initial_index_bw,
                    "counter_color_current": device.initial_index_color,
                    "last_reading_id": False,
                    "last_reading_date": False,
                }
            changed = {}
            for key, value in counter_values.items():
                current = device[key]
                if key == "last_reading_id":
                    current = current.id or False
                if current != value:
                    changed[key] = value
            if changed:
                device.write(changed)

    def action_put_in_repair(self):
        for device in self:
            if device.status != "active":
                raise ValidationError(_(
                    "Only an active device can be put under repair."))
            device.write({"status": "repair"})
        return True

    def action_return_to_service(self):
        for device in self:
            if device.status != "repair":
                raise ValidationError(_(
                    "Only a device under repair can be returned to service."))
            device.write({"status": "active"})
        return True

    def action_retire(self):
        for device in self:
            if device.status == "retired":
                raise ValidationError(_(
                    "Device \"%s\" is already retired.")
                    % device.serial_number)
            device.write({"status": "retired"})
        return True

# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .print_device import period_bounds, period_of


class PrintMeterReading(models.Model):
    _name = "print.meter.reading"
    _description = "Print Meter Reading"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "reading_date desc, id desc"

    name = fields.Char(string=_("Name"), compute="_compute_name", store=True)
    device_id = fields.Many2one(
        "print.device", string=_("Device"), required=True,
        ondelete="restrict", index=True, tracking=True)
    contract_id = fields.Many2one(
        "print.contract", string=_("Contract"), required=True,
        ondelete="restrict", index=True, tracking=True)
    site_id = fields.Many2one(
        "print.site", string=_("Site"), related="device_id.site_id",
        store=True, readonly=True)
    partner_id = fields.Many2one(
        "res.partner", string=_("Partner"), related="device_id.partner_id",
        store=True, readonly=True)
    reading_date = fields.Date(
        string=_("Reading Date"), required=True, index=True, tracking=True,
        default=lambda self: fields.Date.today())
    period = fields.Char(string=_("Period"),
                         compute="_compute_period", store=True, index=True)
    period_start = fields.Date(
        string=_("Period Start"),
        compute="_compute_period", store=True)
    period_end = fields.Date(
        string=_("Period End"),
        compute="_compute_period", store=True)
    index_bw = fields.Integer(string=_("Index B&W"), required=True,
                              tracking=True)
    index_color = fields.Integer(string=_("Index Color"), required=True,
                                 tracking=True)
    # Previous-reading fields are plain stored fields maintained by
    # print.device._recompute_chain (specification §5.2): a stored compute
    # cannot express "previous reading in chronological order" safely on
    # retroactive insertions, the chain rebuild writes them explicitly.
    previous_reading_id = fields.Many2one(
        "print.meter.reading", string=_("Previous Reading"),
        ondelete="set null", readonly=True)
    previous_index_bw = fields.Integer(
        string=_("Previous Index B&W"), required=True, default=0,
        readonly=True)
    previous_index_color = fields.Integer(
        string=_("Previous Index Color"), required=True, default=0,
        readonly=True)
    pages_bw = fields.Integer(
        string=_("Pages B&W"), required=True, default=0,
        compute="_compute_pages", store=True)
    pages_color = fields.Integer(
        string=_("Pages Color"), required=True, default=0,
        compute="_compute_pages", store=True)
    # Float (not Monetary) for the same reason as on the contract:
    # 4-decimal click prices must not be rounded to the currency precision.
    price_per_page_bw = fields.Float(
        string=_("Price per B&W Page"), required=True, default=0.0,
        related="contract_id.price_per_page_bw", store=True, readonly=True,
        digits=(16, 4))
    price_per_page_color = fields.Float(
        string=_("Price per Color Page"), required=True, default=0.0,
        related="contract_id.price_per_page_color", store=True,
        readonly=True, digits=(16, 4))
    minimum_monthly_amount = fields.Monetary(
        string=_("Monthly Minimum Amount"), required=True, default=0.0,
        related="contract_id.minimum_monthly_amount", store=True,
        readonly=True, currency_field="currency_id")
    amount_bw = fields.Monetary(
        string=_("Amount B&W"), required=True, default=0.0,
        compute="_compute_amounts", store=True, currency_field="currency_id")
    amount_color = fields.Monetary(
        string=_("Amount Color"), required=True, default=0.0,
        compute="_compute_amounts", store=True, currency_field="currency_id")
    amount_clicks = fields.Monetary(
        string=_("Click Amount"), required=True, default=0.0,
        compute="_compute_amounts", store=True, currency_field="currency_id")
    amount_billed = fields.Monetary(
        string=_("Billed Amount"), required=True, default=0.0,
        compute="_compute_amounts", store=True, currency_field="currency_id")
    minimum_applied = fields.Boolean(
        string=_("Minimum Applied"), compute="_compute_amounts", store=True)
    is_anomaly = fields.Boolean(
        string=_("Anomaly"), compute="_compute_anomaly", store=True)
    anomaly_threshold_used = fields.Integer(
        string=_("Anomaly Threshold Used"), compute="_compute_anomaly",
        store=False)
    price_bw_snapshot = fields.Float(
        string=_("B&W Price Snapshot"), default=0.0, digits=(16, 4),
        readonly=True, copy=False,
        help=_("Click price frozen at invoicing. 0 means not billed yet."))
    price_color_snapshot = fields.Float(
        string=_("Color Price Snapshot"), default=0.0, digits=(16, 4),
        readonly=True, copy=False,
        help=_("Click price frozen at invoicing. 0 means not billed yet."))
    minimum_snapshot = fields.Monetary(
        string=_("Minimum Snapshot"), default=0.0,
        currency_field="currency_id", readonly=True, copy=False,
        help=_("Monthly minimum frozen at invoicing."))
    billing_period_id = fields.Many2one(
        "print.billing.period", string=_("Billing Period"),
        ondelete="restrict", readonly=True, copy=False,
        help=_("Set at invoicing; locks the reading (specification §5.6)."))
    user_id = fields.Many2one(
        "res.users", string=_("Entered By"), required=True,
        default=lambda self: self.env.user)
    notes = fields.Text(string=_("Notes"))
    company_id = fields.Many2one(
        "res.company", string=_("Company"), required=True,
        default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(
        "res.currency", string=_("Currency"), related="company_id.currency_id",
        store=True, readonly=True)

    _sql_constraints = [
        ("print_reading_device_period_unique",
         "UNIQUE(device_id, period)",
         _("A reading already exists for this device and this period.")),
        ("print_reading_indexes_non_negative",
         "CHECK(index_bw >= 0 AND index_color >= 0)",
         _("Reading indexes cannot be negative.")),
    ]

    @api.constrains("device_id", "period")
    def _check_device_period_unique(self):
        for reading in self:
            if not (reading.device_id and reading.period):
                continue
            others = self.search([
                ("device_id", "=", reading.device_id.id),
                ("period", "=", reading.period),
                ("id", "!=", reading.id),
            ], limit=1)
            if others:
                raise ValidationError(_(
                    "A reading already exists for this device and this "
                    "period (%s).") % reading.period)

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends("device_id.serial_number", "period")
    def _compute_name(self):
        for reading in self:
            reading.name = "%s - %s" % (
                reading.device_id.serial_number or "", reading.period or "")

    @api.depends("reading_date")
    def _compute_period(self):
        for reading in self:
            if reading.reading_date:
                reading.period = period_of(reading.reading_date)
                start, end = period_bounds(reading.period)
                reading.period_start = start
                reading.period_end = end
            else:
                reading.period = False
                reading.period_start = False
                reading.period_end = False

    @api.depends("index_bw", "index_color",
                 "previous_index_bw", "previous_index_color")
    def _compute_pages(self):
        for reading in self:
            reading.pages_bw = reading.index_bw - reading.previous_index_bw
            reading.pages_color = \
                reading.index_color - reading.previous_index_color

    @api.depends("pages_bw", "pages_color",
                 "price_per_page_bw", "price_per_page_color",
                 "minimum_monthly_amount",
                 "price_bw_snapshot", "price_color_snapshot",
                 "minimum_snapshot", "billing_period_id")
    def _compute_amounts(self):
        for reading in self:
            # Once billed, amounts are frozen on the snapshots so a later
            # contract price change cannot rewrite an issued invoice amount.
            if reading.billing_period_id:
                price_bw = reading.price_bw_snapshot
                price_color = reading.price_color_snapshot
                minimum = reading.minimum_snapshot
            else:
                price_bw = reading.price_per_page_bw
                price_color = reading.price_per_page_color
                minimum = reading.minimum_monthly_amount
            amount_bw = reading.pages_bw * price_bw
            amount_color = reading.pages_color * price_color
            currency = reading.currency_id
            clicks = currency.round(amount_bw + amount_color) if currency \
                else round(amount_bw + amount_color, 2)
            reading.amount_bw = amount_bw
            reading.amount_color = amount_color
            reading.amount_clicks = clicks
            reading.amount_billed = max(minimum, clicks)
            reading.minimum_applied = clicks < minimum

    @api.model
    def _global_anomaly_threshold(self):
        # sudo: ir.config_parameter is restricted to administrators, but
        # only our own technical key is read here (specification §7).
        params = self.env["ir.config_parameter"].sudo()
        get_param = getattr(params, "get_param", None)
        if get_param:
            param = get_param(
                "print_fleet.anomaly_threshold_pages", "10000")
        else:  # Odoo 20 removed get_param()
            record = params.search(
                [("key", "=", "print_fleet.anomaly_threshold_pages")],
                limit=1)
            param = record.value if record else "10000"
        try:
            return int(float(param))
        except (TypeError, ValueError):
            return 10000

    @api.depends("pages_bw", "pages_color", "device_id.anomaly_threshold_pages")
    def _compute_anomaly(self):
        global_threshold = self._global_anomaly_threshold()
        for reading in self:
            threshold = reading.device_id.anomaly_threshold_pages or \
                global_threshold
            reading.anomaly_threshold_used = threshold
            reading.is_anomaly = threshold > 0 and (
                reading.pages_bw > threshold
                or reading.pages_color > threshold)

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains("index_bw", "index_color", "reading_date", "device_id")
    def _check_decreasing_indexes(self):
        Reading = self.env["print.meter.reading"]
        for reading in self:
            if not reading.device_id or not reading.reading_date:
                continue
            domain = [("device_id", "=", reading.device_id.id),
                      ("id", "!=", reading.id)]
            previous = Reading.search(
                domain + [("reading_date", "<", reading.reading_date)],
                order="reading_date desc, id desc", limit=1)
            following = Reading.search(
                domain + [("reading_date", ">", reading.reading_date)],
                order="reading_date asc, id asc", limit=1)
            previous_bw = previous.index_bw if previous else \
                reading.device_id.initial_index_bw
            previous_color = previous.index_color if previous else \
                reading.device_id.initial_index_color
            serial = reading.device_id.serial_number
            if reading.index_bw < previous_bw:
                raise ValidationError(_(
                    "The B&W index of device \"%s\" (%s) is lower than the "
                    "previous index (%s).")
                    % (serial, reading.index_bw, previous_bw))
            if reading.index_color < previous_color:
                raise ValidationError(_(
                    "The colour index of device \"%s\" (%s) is lower than "
                    "the previous index (%s).")
                    % (serial, reading.index_color, previous_color))
            if following:
                if following.index_bw < reading.index_bw:
                    raise ValidationError(_(
                        "The B&W index (%s) is higher than the following "
                        "reading of device \"%s\" (%s): the following "
                        "reading would become decreasing.")
                        % (reading.index_bw, serial, following.index_bw))
                if following.index_color < reading.index_color:
                    raise ValidationError(_(
                        "The colour index (%s) is higher than the following "
                        "reading of device \"%s\" (%s): the following "
                        "reading would become decreasing.")
                        % (reading.index_color, serial,
                           following.index_color))

    @api.constrains("contract_id", "device_id")
    def _check_contract_device(self):
        for reading in self:
            contract = reading.contract_id
            if contract and reading.device_id and \
                    contract.device_id != reading.device_id:
                raise ValidationError(_(
                    "Contract \"%s\" does not belong to device \"%s\".")
                    % (contract.name or _("(new)"),
                       reading.device_id.serial_number))
            if contract and contract.state == "terminated":
                raise ValidationError(_(
                    "Contract \"%s\" is terminated and accepts no new "
                    "reading.") % (contract.name or _("(new)")))

    @api.constrains("company_id", "device_id", "contract_id")
    def _check_companies(self):
        for reading in self:
            if reading.device_id and \
                    reading.company_id != reading.device_id.company_id:
                raise ValidationError(_(
                    "The device of this reading belongs to another company."))
            if reading.contract_id and \
                    reading.company_id != reading.contract_id.company_id:
                raise ValidationError(_(
                    "The contract of this reading belongs to another "
                    "company."))

    # ------------------------------------------------------------------
    # CRUD: chain rebuild and billed-reading lock (specification §5.2/§5.6)
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        device_ids = {vals.get("device_id") for vals in vals_list} - {None}
        companies = {}
        if device_ids:
            for device in self.env["print.device"].browse(device_ids):
                companies[device.id] = device.company_id.id
        for vals in vals_list:
            if not vals.get("company_id") and vals.get("device_id"):
                vals["company_id"] = companies.get(vals["device_id"])
        readings = super().create(vals_list)
        readings.mapped("device_id")._recompute_chain()
        return readings

    def write(self, vals):
        lock_fields = {"index_bw", "index_color", "reading_date",
                       "device_id", "contract_id"}
        if lock_fields & set(vals):
            for reading in self:
                if reading.billing_period_id:
                    raise ValidationError(_(
                        "Reading already billed on period %s: it can no "
                        "longer be modified.")
                        % (reading.billing_period_id.name
                           or reading.period))
        devices_before = self.mapped("device_id")
        result = super().write(vals)
        if lock_fields & set(vals):
            devices_after = self.mapped("device_id")
            (devices_before | devices_after)._recompute_chain()
        return result

    def unlink(self):
        for reading in self:
            if reading.billing_period_id:
                raise ValidationError(_(
                    "Reading already billed on period %s: it cannot be "
                    "deleted.")
                    % (reading.billing_period_id.name or reading.period))
        devices = self.mapped("device_id")
        result = super().unlink()
        devices._recompute_chain()
        return result

    # ------------------------------------------------------------------
    # Dashboard (specification §8, frozen contract for the frontend)
    # ------------------------------------------------------------------
    @api.model
    def get_dashboard_data(self):
        today = fields.Date.today()
        current = period_of(today)
        previous = period_of(
            today.replace(day=1) - timedelta(days=1))
        company = self.env.company
        Device = self.env["print.device"]

        due = Device._get_due_devices(current, company=company)
        readings_current = self.search([
            ("period", "=", current),
            ("company_id", "=", company.id),
        ])
        read_devices = readings_current.mapped("device_id")
        missing = [device for device in due if device not in read_devices]

        periods_current = self.env["print.billing.period"].search([
            ("period", "=", current),
            ("company_id", "=", company.id),
        ])
        draft_moves = periods_current.mapped("invoice_id").filtered(
            lambda move: move.state == "draft" and
            move.move_type == "out_invoice")
        revenue = sum(draft_moves.mapped("amount_untaxed"))

        anomalies = self.search([
            ("period", "=", current),
            ("is_anomaly", "=", True),
            ("company_id", "=", company.id),
        ], order="reading_date desc, id desc")
        horizon = today + timedelta(days=30)
        expiring = self.env["print.contract"].search([
            ("state", "=", "active"),
            ("company_id", "=", company.id),
            ("end_date", ">=", today),
            ("end_date", "<=", horizon),
        ], order="end_date asc, id asc")

        return {
            "period_current": current,
            "period_previous": previous,
            "machines_active": Device.search_count([
                ("status", "=", "active"),
                ("company_id", "=", company.id),
            ]),
            "missing_current_count": len(missing),
            "missing_current_devices": [
                {
                    "device_id": device.id,
                    "serial_number": device.serial_number,
                    "site_name": device.site_id.name or "",
                    "brand_model": device.brand_model or "",
                }
                for device in missing
            ],
            "current_period_draft_revenue": revenue,
            "anomalies_count": len(anomalies),
            "anomalies": [
                {
                    "reading_id": reading.id,
                    "serial_number":
                        reading.device_id.serial_number or "",
                    "period": reading.period,
                    "pages_bw": reading.pages_bw,
                    "pages_color": reading.pages_color,
                    "threshold": reading.anomaly_threshold_used,
                }
                for reading in anomalies
            ],
            "contracts_expiring_30d_count": len(expiring),
            "contracts_expiring": [
                {
                    "contract_id": contract.id,
                    "name": contract.name or "",
                    "serial_number":
                        contract.device_id.serial_number or "",
                    "site_name": contract.site_id.name or "",
                    "end_date": str(contract.end_date) if contract.end_date
                        else False,
                }
                for contract in expiring
            ],
            "incomplete_periods_count":
                self.env["print.billing.period"].search_count([
                    ("state", "=", "incomplete"),
                    ("company_id", "=", company.id),
                ]),
            "currency_symbol": company.currency_id.symbol or "",
        }

# -*- coding: utf-8 -*-
from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class PrintContract(models.Model):
    _name = "print.contract"
    _description = "Print Contract"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "start_date desc, id desc"

    name = fields.Char(string=_("Reference"), required=False, readonly=True,
                       copy=False, index=True,
                       help=_("Sequence PF/<year>/<number>, assigned on "
                              "creation when not provided."))
    device_id = fields.Many2one(
        "print.device", string=_("Device"), required=True,
        ondelete="restrict", index=True, tracking=True)
    site_id = fields.Many2one(
        "print.site", string=_("Site"), related="device_id.site_id",
        store=True, readonly=True)
    partner_id = fields.Many2one(
        "res.partner", string=_("Partner"), related="device_id.partner_id",
        store=True, readonly=True)
    user_id = fields.Many2one(
        "res.users", string=_("Responsible"), required=True,
        default=lambda self: self.env.user)
    start_date = fields.Date(
        string=_("Start Date"), required=True,
        default=lambda self: fields.Date.today(), tracking=True)
    end_date = fields.Date(string=_("End Date"), tracking=True,
                           help=_("Empty means no expiry date."))
    state = fields.Selection(
        [("draft", _("Draft")),
         ("active", _("Active")),
         ("expired", _("Expired")),
         ("terminated", _("Terminated"))],
        string=_("State"), required=True, default="draft", index=True,
        tracking=True)
    # Click prices are Float with 4 decimals on purpose: a Monetary field
    # with a currency_field is rounded to the currency precision (2
    # decimals) on write, which would turn 0.0080 into 0.01 (spec §14,
    # AT-07). Amounts stay Monetary.
    price_per_page_bw = fields.Float(
        string=_("Price per B&W Page"), required=True, default=0.0,
        digits=(16, 4), tracking=True,
        help=_("B&W click price, tax excluded."))
    price_per_page_color = fields.Float(
        string=_("Price per Color Page"), required=True, default=0.0,
        digits=(16, 4), tracking=True,
        help=_("Colour click price, tax excluded."))
    minimum_monthly_amount = fields.Monetary(
        string=_("Monthly Minimum Amount"), required=True, default=0.0,
        currency_field="currency_id", tracking=True,
        help=_("Minimum monthly amount, tax excluded, per machine."))
    product_id = fields.Many2one(
        "product.product", string=_("Billing Product"), required=True,
        ondelete="restrict",
        default=lambda self: self.env.ref(
            "print_fleet_manager.product_clicks",
            raise_if_not_found=False),
        domain="[('type', '=', 'service')]")
    reading_ids = fields.One2many("print.meter.reading", "contract_id",
                                  string=_("Meter Readings"))
    expiry_alert_sent_date = fields.Date(
        string=_("Expiry Alert Sent Date"), readonly=True, copy=False)
    days_to_expiry = fields.Integer(
        string=_("Days to Expiry"), compute="_compute_days_to_expiry",
        search="_search_days_to_expiry", store=False)
    notes = fields.Text(string=_("Notes"))
    company_id = fields.Many2one(
        "res.company", string=_("Company"), required=True,
        default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(
        "res.currency", string=_("Currency"), related="company_id.currency_id",
        store=True, readonly=True)

    _sql_constraints = [
        ("print_contract_amounts_non_negative",
         "CHECK(price_per_page_bw >= 0 AND price_per_page_color >= 0 "
         "AND minimum_monthly_amount >= 0)",
         _("Click prices and the monthly minimum cannot be negative.")),
    ]

    @api.depends("end_date", "state")
    def _compute_days_to_expiry(self):
        today = fields.Date.today()
        for contract in self:
            if contract.state == "active" and contract.end_date:
                contract.days_to_expiry = (contract.end_date - today).days
            else:
                contract.days_to_expiry = 0

    @api.model
    def _search_days_to_expiry(self, operator, value):
        today = fields.Date.today()
        try:
            days = int(value)
        except (TypeError, ValueError):
            return [("id", "=", 0)]
        target = today + timedelta(days=days)
        base = [("state", "=", "active"), ("end_date", "!=", False)]
        if operator in ("<=", "<"):
            return base + [("end_date", ">=", today),
                           ("end_date", "<", target + timedelta(days=1))]
        if operator in (">=", ">"):
            return base + [("end_date", ">=", target)]
        # "=" and "!=" : days_to_expiry is 0 unless active with an end date.
        if days == 0:
            equal_domain = ["|", ("state", "!=", "active"),
                            "|", ("end_date", "=", False),
                            ("end_date", "=", today)]
        else:
            equal_domain = base + [("end_date", "=", target)]
        if operator == "=":
            return equal_domain
        if operator == "!=":
            return ["!"] + equal_domain
        return base

    @api.constrains("start_date", "end_date")
    def _check_dates(self):
        for contract in self:
            if contract.end_date and \
                    contract.end_date < contract.start_date:
                raise ValidationError(_(
                    "The end date of contract \"%s\" cannot be before its "
                    "start date (%s).")
                    % (contract.name or _("(new)"), contract.start_date))

    @api.constrains("state", "device_id", "start_date", "end_date")
    def _check_no_overlapping_active_contract(self):
        Contract = self.env["print.contract"]
        for contract in self:
            if contract.state != "active":
                continue
            start = contract.start_date or date.min
            end = contract.end_date or date.max
            others = Contract.search([
                ("device_id", "=", contract.device_id.id),
                ("state", "=", "active"),
                ("id", "!=", contract.id),
            ])
            for other in others:
                other_start = other.start_date or date.min
                other_end = other.end_date or date.max
                if start <= other_end and other_start <= end:
                    raise ValidationError(_(
                        "Device \"%s\" already has an active contract "
                        "(\"%s\") overlapping this period.")
                        % (contract.device_id.serial_number, other.name))

    @api.constrains("company_id", "device_id")
    def _check_company_device(self):
        for contract in self:
            if contract.device_id and \
                    contract.company_id != contract.device_id.company_id:
                raise ValidationError(_(
                    "The device of contract \"%s\" belongs to another "
                    "company.")
                    % (contract.name or _("(new)")))

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name"):
                vals["name"] = Sequence.next_by_code("print.contract")
        return super().create(vals_list)

    def action_activate(self):
        today = fields.Date.today()
        for contract in self:
            if contract.end_date and contract.end_date < today:
                raise ValidationError(_(
                    "Contract \"%s\" ends on %s, in the past: fix the end "
                    "date before activating it.")
                    % (contract.name, contract.end_date))
            contract.write({"state": "active"})
        return True

    def action_terminate(self):
        self.write({"state": "terminated"})
        return True

    def action_back_to_draft(self):
        if not self.env.user.has_group(
                "print_fleet_manager.print_fleet_group_manager"):
            raise AccessError(_(
                "Only a Print Fleet manager can return a contract to "
                "draft."))
        self.write({
            "state": "draft",
            "expiry_alert_sent_date": False,
        })
        return True

    @api.model
    def cron_contract_expiry_alerts(self, today=None):
        """Daily cron (specification §7 C4): expire and warn at J-30."""
        from .print_billing_period import _send_mail

        today = today or fields.Date.today()
        horizon = today + timedelta(days=30)
        Contract = self.env["print.contract"]

        expired = Contract.search([
            ("state", "=", "active"),
            ("end_date", "<", today),
        ])
        for contract in expired:
            contract.write({"state": "expired"})
            contract.message_post(body=_(
                "Contract expired on %s (automatic daily check).")
                % contract.end_date)

        candidates = Contract.search([
            ("state", "=", "active"),
            ("end_date", ">=", today),
            ("end_date", "<=", horizon),
        ])
        for contract in candidates:
            # NULL dates never match '!=' in SQL: filter in Python.
            if contract.expiry_alert_sent_date == today:
                continue
            recipient = contract.user_id.email or False
            if not recipient:
                contract.message_post(body=_(
                    "Contract \"%s\" expires on %s but the responsible "
                    "user has no e-mail address.")
                    % (contract.name, contract.end_date))
                continue
            subject = _("Contract %s expires on %s - %s") % (
                contract.name, contract.end_date,
                contract.device_id.serial_number)
            body = _(
                "Contract %s for device %s (site %s) expires on %s."
            ) % (
                contract.name, contract.device_id.serial_number,
                contract.site_id.name or "", contract.end_date)
            _send_mail(self.env, recipient, subject, body)
            contract.write({"expiry_alert_sent_date": today})
        return True

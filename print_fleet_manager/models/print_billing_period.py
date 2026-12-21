# -*- coding: utf-8 -*-
import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .print_device import period_bounds, period_of

_logger = logging.getLogger(__name__)


def _send_mail(env, email_to, subject, body_html):
    """Create one outgoing mail (never a company_id: field absent on
    mail.mail, specification §7). Returns the mail record or False."""
    if not email_to:
        return False
    return env["mail.mail"].create({
        "email_to": email_to,
        "email_from": env.company.email or False,
        "subject": subject,
        "body_html": body_html or "",
    })


class PrintBillingPeriod(models.Model):
    _name = "print.billing.period"
    _description = "Print Billing Period"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "period desc, id desc"

    name = fields.Char(string=_("Name"), compute="_compute_name", store=True)
    site_id = fields.Many2one(
        "print.site", string=_("Site"), required=True, ondelete="restrict",
        index=True, tracking=True)
    partner_id = fields.Many2one(
        "res.partner", string=_("Partner"), related="site_id.partner_id",
        store=True, readonly=True)
    period = fields.Char(string=_("Period"), required=True, index=True,
                         help=_("Format YYYY-MM."))
    period_start = fields.Date(string=_("Period Start"),
                               compute="_compute_period_dates", store=True)
    period_end = fields.Date(string=_("Period End"),
                             compute="_compute_period_dates", store=True)
    state = fields.Selection(
        [("pending", _("Pending")),
         ("incomplete", _("Incomplete - missing readings")),
         ("generated", _("Invoice Generated"))],
        string=_("State"), required=True, default="pending", index=True,
        tracking=True)
    invoice_id = fields.Many2one(
        "account.move", string=_("Invoice"), ondelete="restrict",
        readonly=True, copy=False)
    missing_device_count = fields.Integer(
        string=_("Missing Device Count"), required=True, default=0)
    incomplete_reason = fields.Text(string=_("Incomplete Reason"),
                                    help=_("Serial numbers of the devices "
                                           "without a reading."))
    generated_at = fields.Datetime(string=_("Generated At"), readonly=True,
                                   copy=False)
    reminder_sent = fields.Boolean(string=_("Reminder Sent"), default=False,
                                   readonly=True, copy=False)
    last_relaunch_date = fields.Date(string=_("Last Relaunch Date"),
                                     readonly=True, copy=False)
    company_id = fields.Many2one(
        "res.company", string=_("Company"), required=True,
        default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(
        "res.currency", string=_("Currency"), related="company_id.currency_id",
        store=True, readonly=True)

    _sql_constraints = [
        ("print_billing_period_site_period_unique",
         "UNIQUE(site_id, period)",
         _("A billing period already exists for this site and period.")),
    ]

    @api.depends("site_id.code", "period")
    def _compute_name(self):
        for period_rec in self:
            period_rec.name = "%s - %s" % (
                period_rec.site_id.code or "", period_rec.period or "")

    @api.depends("period")
    def _compute_period_dates(self):
        for period_rec in self:
            try:
                start, end = period_bounds(period_rec.period)
            except (TypeError, ValueError, IndexError):
                start = end = False
            period_rec.period_start = start
            period_rec.period_end = end

    @api.constrains("company_id", "site_id")
    def _check_company_site(self):
        for period_rec in self:
            if period_rec.site_id and \
                    period_rec.company_id != period_rec.site_id.company_id:
                raise ValidationError(_(
                    "The site of this billing period belongs to another "
                    "company."))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @api.model
    def ensure_period(self, site, period):
        """Get or create the unique billing period of a site (spec §4.5)."""
        if isinstance(site, int):
            site = self.env["print.site"].browse(site)
        existing = self.search([
            ("site_id", "=", site.id),
            ("period", "=", period),
        ], limit=1)
        if existing:
            return existing
        return self.create({
            "site_id": site.id,
            "period": period,
            "company_id": site.company_id.id or self.env.company.id,
        })

    @api.model
    def _due_readings_by_device(self, period, devices):
        readings = self.env["print.meter.reading"].search([
            ("device_id", "in", devices.ids),
            ("period", "=", period),
        ])
        return {reading.device_id.id: reading for reading in readings}

    @api.model
    def _missing_by_site(self, period):
        """Map site -> missing due devices for a period (spec §6.1)."""
        due = self.env["print.device"]._get_due_devices(period)
        if not due:
            return {}
        readings = self.env["print.meter.reading"].search([
            ("device_id", "in", due.ids),
            ("period", "=", period),
        ])
        read_device_ids = set(readings.mapped("device_id").ids)
        missing_by_site = {}
        for device in due:
            if device.id not in read_device_ids:
                missing_by_site.setdefault(
                    device.site_id, self.env["print.device"].browse())
                missing_by_site[device.site_id] |= device
        return missing_by_site

    def _get_due_and_missing(self):
        due = self.env["print.device"]._get_due_devices(
            self.period, site=self.site_id)
        by_device = self._due_readings_by_device(self.period, due)
        missing = due.filtered(lambda d: d.id not in by_device)
        return due, by_device, missing

    # ------------------------------------------------------------------
    # Invoice generation (specification §6.4, exact algorithm)
    # ------------------------------------------------------------------
    def action_generate_invoice(self):
        self.ensure_one()
        ref = "PF-%s-%s" % (self.site_id.code or "", self.period)
        company = self.company_id
        Move = self.env["account.move"]

        # 1. Idempotence first: period link, then search by reference.
        if self.invoice_id:
            return self.invoice_id
        existing = Move.search([
            ("move_type", "=", "out_invoice"),
            ("company_id", "=", company.id),
            ("ref", "=", ref),
            ("state", "!=", "cancel"),
        ], limit=1)
        if existing:
            self._stamp_readings(existing)
            self.write({
                "state": "generated",
                "invoice_id": existing.id,
                "generated_at": self.generated_at or fields.Datetime.now(),
                "missing_device_count": 0,
                "incomplete_reason": False,
            })
            return existing

        # 2. Completeness: never invoice partially.
        due, by_device, missing = self._get_due_and_missing()
        if missing:
            serials = ", ".join(missing.mapped("serial_number"))
            self.write({
                "state": "incomplete",
                "missing_device_count": len(missing),
                "incomplete_reason": serials,
            })
            self.message_post(body=_(
                "Invoice generation skipped for %s: missing meter "
                "readings for %s.") % (self.period, serials))
            return False
        if not due:
            raise ValidationError(_(
                "No device with an active contract owes a reading for "
                "site \"%s\" on period %s.")
                % (self.site_id.name, self.period))

        # 3. Draft invoice shell.
        journal = self.env["account.journal"].search([
            ("type", "=", "sale"),
            ("company_id", "=", company.id),
        ], order="id asc", limit=1)
        if not journal:
            raise ValidationError(_(
                "No sale journal exists for company \"%s\": create one "
                "before generating click invoices.") % company.name)
        currency = company.currency_id
        symbol = currency.symbol or ""

        # 4. Lines per due machine, sorted by serial number.
        line_commands = []
        for device in due.sorted("serial_number"):
            reading = by_device[device.id]
            contract = reading.contract_id
            product = contract.product_id
            tax_ids = product.taxes_id.ids if product else []
            label = device.serial_number
            if device.brand_model:
                label = "%s (%s)" % (label, device.brand_model)
            machine_total = 0.0
            if reading.pages_bw > 0:
                line_commands.append(fields.Command.create({
                    "product_id": product.id,
                    "name": "%s - %s - NB" % (label, self.period),
                    "quantity": float(reading.pages_bw),
                    "price_unit": reading.price_per_page_bw,
                    "tax_ids": [fields.Command.set(tax_ids)] if tax_ids
                               else [fields.Command.clear()],
                }))
                machine_total += reading.pages_bw * \
                    reading.price_per_page_bw
            if reading.pages_color > 0:
                line_commands.append(fields.Command.create({
                    "product_id": product.id,
                    "name": "%s - %s - Couleur" % (label, self.period),
                    "quantity": float(reading.pages_color),
                    "price_unit": reading.price_per_page_color,
                    "tax_ids": [fields.Command.set(tax_ids)] if tax_ids
                               else [fields.Command.clear()],
                }))
                machine_total += reading.pages_color * \
                    reading.price_per_page_color
            subtotal = currency.round(machine_total) if currency \
                else round(machine_total, 2)
            minimum = reading.minimum_monthly_amount
            if minimum > subtotal:
                adjustment = currency.round(minimum - subtotal) \
                    if currency else round(minimum - subtotal, 2)
                line_commands.append(fields.Command.create({
                    "product_id": product.id,
                    "name": _("%(serial)s - Monthly minimum %(period)s "
                              "(minimum %(amount)s %(symbol)s HT applied)")
                    % {
                        "serial": device.serial_number,
                        "period": self.period,
                        "amount": "%.2f" % minimum,
                        "symbol": symbol,
                    },
                    "quantity": 1.0,
                    "price_unit": adjustment,
                    "tax_ids": [fields.Command.set(tax_ids)] if tax_ids
                               else [fields.Command.clear()],
                }))

        invoice = Move.create({
            "move_type": "out_invoice",
            "partner_id": self.partner_id.id,
            "invoice_date": self.period_end,
            "company_id": company.id,
            "journal_id": journal.id,
            "ref": ref,
            "invoice_origin": "PrintFleet %s" % self.period,
            "invoice_line_ids": line_commands,
        })

        # 5. Snapshots and lock, 6. close the period.
        self._stamp_readings(invoice)
        self.write({
            "state": "generated",
            "invoice_id": invoice.id,
            "generated_at": fields.Datetime.now(),
            "missing_device_count": 0,
            "incomplete_reason": False,
        })
        return invoice

    def _stamp_readings(self, invoice):
        readings = self.env["print.meter.reading"].search([
            ("site_id", "=", self.site_id.id),
            ("period", "=", self.period),
            ("billing_period_id", "=", False),
        ])
        # Only due devices of this period are stamped.
        due_ids = set(self.env["print.device"]._get_due_devices(
            self.period, site=self.site_id).ids)
        readings = readings.filtered(
            lambda reading: reading.device_id.id in due_ids)
        for reading in readings:
            reading.write({
                "price_bw_snapshot": reading.price_per_page_bw,
                "price_color_snapshot": reading.price_per_page_color,
                "minimum_snapshot": reading.minimum_monthly_amount,
                "billing_period_id": self.id,
            })
        return readings

    # ------------------------------------------------------------------
    # Scheduled jobs (specification §7)
    # ------------------------------------------------------------------
    @api.model
    def cron_remind_readings(self, today=None):
        """C1: J-3 reminder for the current period, once per period."""
        today = today or fields.Date.today()
        current = period_of(today)
        _period_start, period_end = period_bounds(current)
        if not (period_end - timedelta(days=3) <= today <= period_end):
            return True
        missing_by_site = self._missing_by_site(current)
        for site, missing in missing_by_site.items():
            period_rec = self.ensure_period(site, current)
            if period_rec.reminder_sent:
                continue
            serials = ", ".join(missing.mapped("serial_number"))
            recipient = site.contact_email
            if recipient:
                subject = _("Meter readings for %s - %s") % (
                    current, site.name)
                body = _(
                    "Please send the meter readings for %s (site %s). "
                    "Missing devices: %s.") % (current, site.name, serials)
                _send_mail(self.env, recipient, subject, body)
            else:
                site.message_post(body=_(
                    "Missing meter readings for %s: %s (no contact "
                    "e-mail on the site).") % (current, serials))
            period_rec.write({"reminder_sent": True})
        return True

    @api.model
    def cron_relaunch_missing(self, today=None):
        """C2: days 1-7 relaunch for the previous period, max 1/day."""
        today = today or fields.Date.today()
        if today.day > 7:
            return True
        period = period_of(today.replace(day=1) - timedelta(days=1))
        missing_by_site = self._missing_by_site(period)
        for site, missing in missing_by_site.items():
            period_rec = self.ensure_period(site, period)
            serials = ", ".join(missing.mapped("serial_number"))
            values = {
                "missing_device_count": len(missing),
                "incomplete_reason": serials,
            }
            if period_rec.state != "generated":
                values["state"] = "incomplete"
            period_rec.write(values)
            if period_rec.last_relaunch_date == today:
                continue
            recipient = site.contact_email
            if recipient:
                subject = _("Meter reading relaunch for %s - %s") % (
                    period, site.name)
                body = _(
                    "Meter readings are still missing for %s (site %s) "
                    "for devices: %s. Please send them as soon as "
                    "possible.") % (period, site.name, serials)
                _send_mail(self.env, recipient, subject, body)
            else:
                period_rec.message_post(body=_(
                    "Relaunch: meter readings still missing for %s "
                    "(no contact e-mail on the site).") % serials)
            period_rec.write({"last_relaunch_date": today})
        return True

    @api.model
    def cron_generate_previous_period(self, today=None):
        """C3: monthly generation of the previous period (spec §6.4)."""
        today = today or fields.Date.today()
        period = period_of(today.replace(day=1) - timedelta(days=1))
        due = self.env["print.device"]._get_due_devices(period)
        sites = due.mapped("site_id")
        for site in sites:
            period_rec = self.ensure_period(site, period)
            try:
                period_rec.action_generate_invoice()
            except ValidationError as exc:
                _logger.warning(
                    "PrintFleet invoice generation failed for site %s "
                    "period %s: %s", site.id, period, exc)
                period_rec.message_post(body=str(exc))
        return True

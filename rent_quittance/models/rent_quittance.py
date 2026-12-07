# -*- coding: utf-8 -*-
import calendar
from datetime import date
from xml.sax.saxutils import escape as html_escape

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def _month_bounds(day):
    last = calendar.monthrange(day.year, day.month)[1]
    return date(day.year, day.month, 1), date(day.year, day.month, last)


class RentLease(models.Model):
    _name = "rent.lease"
    _description = "Rental Lease"
    _order = "date_start desc, id desc"

    name = fields.Char(required=True, help="Lease title, e.g. apartment address.")
    tenant_id = fields.Many2one(
        "res.partner", string="Tenant", required=True)
    property_name = fields.Char(string="Rented Property")
    property_type = fields.Selection(
        [("apartment", "Apartment"), ("house", "House"), ("office", "Office"),
         ("shop", "Shop"), ("room", "Room"), ("other", "Other")],
        string="Property Type", default="apartment")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    date_start = fields.Date(required=True, default=fields.Date.context_today)
    date_end = fields.Date()
    monthly_rent = fields.Monetary(
        string="Monthly Rent (excl. Charges)", currency_field="currency_id",
        required=True, default=0.0)
    monthly_charges = fields.Monetary(
        string="Monthly Charges Provision", currency_field="currency_id",
        default=0.0)
    total_monthly = fields.Monetary(
        string="Total Monthly Amount", currency_field="currency_id",
        compute="_compute_total_monthly", store=True)
    deposit_amount = fields.Monetary(
        string="Security Deposit", currency_field="currency_id", default=0.0)
    payment_day = fields.Integer(
        string="Payment Day", default=5,
        help="Day of the month on which the rent is due (1 to 28).")
    sepa_mandate = fields.Char(
        string="SEPA Mandate Reference",
        help="Reference of the tenant's SEPA direct-debit mandate, if rent "
             "is collected by direct debit.")
    state = fields.Selection(
        [("draft", "Draft"), ("active", "Active"), ("ended", "Ended"),
         ("cancelled", "Cancelled")],
        default="active", required=True)
    receipt_ids = fields.One2many(
        "rent.receipt", "lease_id", string="Rent Receipts")
    next_receipt_date = fields.Date(
        string="Next Due Date", compute="_compute_next_receipt_date")
    notes = fields.Text()

    @api.depends("monthly_rent", "monthly_charges")
    def _compute_total_monthly(self):
        for lease in self:
            lease.total_monthly = (lease.monthly_rent or 0.0) \
                + (lease.monthly_charges or 0.0)

    @api.depends("payment_day")
    def _compute_next_receipt_date(self):
        today = fields.Date.context_today(self)
        for lease in self:
            day = min(max(lease.payment_day or 1, 1), 28)
            candidate = date(today.year, today.month, day)
            if candidate < today:
                month = today.month + 1
                year = today.year + (month - 1) // 12
                month = (month - 1) % 12 + 1
                candidate = date(year, month, day)
            lease.next_receipt_date = candidate

    @api.constrains("payment_day", "monthly_rent", "monthly_charges",
                    "deposit_amount")
    def _check_values(self):
        for lease in self:
            if lease.payment_day < 1 or lease.payment_day > 28:
                raise ValidationError(_("Payment day must be between 1 and 28."))
            if lease.monthly_rent < 0 or lease.monthly_charges < 0 \
                    or lease.deposit_amount < 0:
                raise ValidationError(_("Amounts cannot be negative."))

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for lease in self:
            if lease.date_end and lease.date_end < lease.date_start:
                raise ValidationError(_("End date must be after start date."))

    def _due_date_for_month(self, period_start):
        day = min(max(self.payment_day or 1, 1), 28)
        last = calendar.monthrange(period_start.year, period_start.month)[1]
        return date(period_start.year, period_start.month, min(day, last))

    def action_generate_current_receipt(self):
        today = fields.Date.context_today(self)
        start, end = _month_bounds(today)
        for lease in self:
            existing = self.env["rent.receipt"].search([
                ("lease_id", "=", lease.id),
                ("period_start", "=", start),
                ("period_end", "=", end),
            ], limit=1)
            if existing:
                continue
            self.env["rent.receipt"].create({
                "lease_id": lease.id,
                "period_start": start,
                "period_end": end,
                "due_date": lease._due_date_for_month(start),
                "rent_amount": lease.monthly_rent,
                "charges_amount": lease.monthly_charges,
            })
        return True

    def action_end_lease(self):
        for lease in self:
            lease.state = "ended"
        return True

    @api.model
    def action_generate_monthly_receipts(self):
        leases = self.search([("state", "=", "active")])
        leases.action_generate_current_receipt()
        return True


class RentReceipt(models.Model):
    _name = "rent.receipt"
    _description = "Rent Receipt (Quittance)"
    _order = "period_start desc, id desc"

    lease_id = fields.Many2one(
        "rent.lease", string="Lease", required=True, ondelete="cascade")
    tenant_id = fields.Many2one(
        related="lease_id.tenant_id", store=True, readonly=True)
    company_id = fields.Many2one(
        related="lease_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="lease_id.currency_id", store=True, readonly=True)
    property_name = fields.Char(
        related="lease_id.property_name", readonly=True)
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    due_date = fields.Date(required=True, default=fields.Date.context_today)
    rent_amount = fields.Monetary(
        string="Rent Amount", currency_field="currency_id", default=0.0)
    charges_amount = fields.Monetary(
        string="Charges Amount", currency_field="currency_id", default=0.0)
    amount_total = fields.Monetary(
        string="Total Amount", currency_field="currency_id",
        compute="_compute_total", store=True)
    status = fields.Selection(
        [("draft", "Draft"), ("issued", "Issued"), ("paid", "Paid"),
         ("cancelled", "Cancelled")],
        default="draft", required=True)
    paid = fields.Boolean(default=False)
    paid_date = fields.Date(string="Paid Date")
    payment_method = fields.Selection(
        [("bank_transfer", "Bank Transfer"),
         ("sepa_direct_debit", "SEPA Direct Debit"),
         ("cash", "Cash"), ("card", "Card"), ("cheque", "Cheque"),
         ("other", "Other")],
        string="Payment Method")
    is_overdue = fields.Boolean(
        string="Overdue", compute="_compute_overdue")
    invoice_id = fields.Many2one(
        "account.move", string="Customer Invoice", readonly=True, copy=False)
    reminder_sent_date = fields.Date(
        string="Last Reminder Sent", readonly=True, copy=False)
    notes = fields.Text()

    @api.depends("rent_amount", "charges_amount")
    def _compute_total(self):
        for receipt in self:
            receipt.amount_total = (receipt.rent_amount or 0.0) \
                + (receipt.charges_amount or 0.0)

    @api.depends("due_date", "paid", "status")
    def _compute_overdue(self):
        today = fields.Date.context_today(self)
        for receipt in self:
            receipt.is_overdue = bool(
                not receipt.paid and receipt.status != "cancelled"
                and receipt.due_date and receipt.due_date < today)

    @api.constrains("period_start", "period_end")
    def _check_period(self):
        for receipt in self:
            if receipt.period_end < receipt.period_start:
                raise ValidationError(_("Period end must be after period start."))

    def action_issue(self):
        for receipt in self:
            if receipt.status != "draft":
                raise ValidationError(_("Only draft receipts can be issued."))
            receipt.status = "issued"
        return True

    def action_mark_paid(self):
        for receipt in self:
            receipt.write({
                "paid": True,
                "paid_date": fields.Date.context_today(receipt),
                "status": "paid",
            })
        return True

    def action_create_invoice(self):
        for receipt in self:
            if receipt.invoice_id:
                raise ValidationError(
                    _("An invoice has already been created for this receipt."))
            if receipt.status == "cancelled":
                raise ValidationError(_("Cancelled receipts cannot be invoiced."))
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", receipt.company_id.id),
            ], limit=1)
            if not journal:
                raise ValidationError(
                    _("No sales journal found for this company."))
            period_label = "%s - %s" % (receipt.period_start, receipt.period_end)
            lines = []
            if receipt.rent_amount:
                lines.append((0, 0, {
                    "name": "%s - Rent (%s)" % (
                        receipt.property_name or _("Rented property"),
                        period_label),
                    "quantity": 1.0,
                    "price_unit": receipt.rent_amount,
                }))
            if receipt.charges_amount:
                lines.append((0, 0, {
                    "name": "%s - Charges provision (%s)" % (
                        receipt.property_name or _("Rented property"),
                        period_label),
                    "quantity": 1.0,
                    "price_unit": receipt.charges_amount,
                }))
            if not lines:
                raise ValidationError(
                    _("Nothing to invoice: rent and charges amounts are zero."))
            move = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": receipt.tenant_id.id,
                "journal_id": journal.id,
                "company_id": receipt.company_id.id,
                "currency_id": receipt.currency_id.id,
                "invoice_date": receipt.due_date,
                "invoice_line_ids": lines,
                "ref": _("Rent receipt %s") % period_label,
            })
            receipt.invoice_id = move.id
        return True

    def action_cancel(self):
        for receipt in self:
            if receipt.invoice_id:
                raise ValidationError(
                    _("Receipts linked to an invoice cannot be cancelled."))
            receipt.status = "cancelled"
        return True

    @api.model
    def action_send_overdue_reminders(self):
        today = fields.Date.context_today(self)
        receipts = self.search([
            ("paid", "=", False),
            ("status", "=", "issued"),
            ("due_date", "<", today),
        ])
        for receipt in receipts:
            if receipt.reminder_sent_date and \
                    (today - receipt.reminder_sent_date).days < 7:
                continue
            tenant = receipt.tenant_id
            if not tenant or not tenant.email:
                continue
            period = "%s - %s" % (receipt.period_start, receipt.period_end)
            self.env["mail.mail"].create({
                "subject": _("Rent payment reminder - %s") % period,
                "email_to": tenant.email,
                "body_html": _(
                    "<p>Dear %s,</p>"
                    "<p>Our records show that the rent for %s "
                    "(%s) amounting to %s %s is still unpaid, due on %s.</p>"
                    "<p>Thank you for arranging payment as soon as possible.</p>"
                ) % (
                    html_escape(tenant.display_name),
                    html_escape(receipt.property_name or receipt.lease_id.name),
                    period,
                    receipt.amount_total,
                    html_escape(receipt.currency_id.name or ""),
                    receipt.due_date,
                ),
                "auto_delete": True,
            })
            receipt.reminder_sent_date = today
        return True

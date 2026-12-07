# -*- coding: utf-8 -*-
import calendar
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def _month_end(day):
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


def _next_month(day):
    if day.month == 12:
        return date(day.year + 1, 1, 1)
    return date(day.year, day.month + 1, 1)


class PrepaidDeferred(models.Model):
    _name = "prepaid.deferred"
    _description = "Prepaid / Deferred Accrual"
    _order = "date_start desc, id desc"

    name = fields.Char(
        required=True,
        default=lambda self: "Accrual %s" % fields.Date.context_today(self))
    type = fields.Selection(
        [("prepaid", "Prepaid Expense (CCA)"),
         ("deferred", "Deferred Income (PCA)")],
        string="Type", required=True, default="prepaid")
    partner_id = fields.Many2one("res.partner", string="Partner")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    pl_account_id = fields.Many2one(
        "account.account", string="Expense / Income Account", required=True,
        help="Profit & loss account: expense for CCA, income for PCA.")
    balance_account_id = fields.Many2one(
        "account.account", string="Prepaid / Deferred Account", required=True,
        help="Balance-sheet account: prepaid asset for CCA, "
             "deferred liability for PCA.")
    journal_id = fields.Many2one(
        "account.journal", string="Journal",
        domain="[('type', '=', 'general'), ('company_id', '=', company_id)]")
    amount_total = fields.Monetary(
        string="Total Amount", currency_field="currency_id", required=True)
    date_start = fields.Date(required=True, default=fields.Date.context_today)
    date_end = fields.Date(required=True)
    state = fields.Selection(
        [("draft", "Draft"), ("active", "In Progress"),
         ("closed", "Closed"), ("cancelled", "Cancelled")],
        default="draft")
    line_ids = fields.One2many(
        "prepaid.deferred.line", "entry_id", string="Schedule Lines")
    posted_amount = fields.Monetary(
        string="Posted Amount", currency_field="currency_id",
        compute="_compute_posted_amount", store=True)
    notes = fields.Text()

    @api.depends("line_ids.amount", "line_ids.state")
    def _compute_posted_amount(self):
        for entry in self:
            entry.posted_amount = sum(entry.line_ids.filtered(
                lambda l: l.state == "posted").mapped("amount"))

    @api.constrains("amount_total", "date_start", "date_end")
    def _check_values(self):
        for entry in self:
            if entry.amount_total <= 0:
                raise ValidationError(_("Amount must be positive."))
            if entry.date_end < entry.date_start:
                raise ValidationError(_("End date must be after start date."))

    def _schedule_amounts(self):
        """Return [(period_start, period_end, amount)] prorata temporis."""
        total_days = (self.date_end - self.date_start).days + 1
        periods = []
        current = self.date_start
        while current <= self.date_end:
            mend = _month_end(current)
            period_end = min(mend, self.date_end)
            days = (period_end - current).days + 1
            amount = round(self.amount_total * days / total_days, 2)
            periods.append([current, period_end, amount])
            current = _next_month(period_end)
        if periods:
            booked = sum(p[2] for p in periods[:-1])
            periods[-1][2] = round(self.amount_total - booked, 2)
        return [(p[0], p[1], p[2]) for p in periods]

    def action_generate_schedule(self):
        for entry in self:
            if any(l.state == "posted" for l in entry.line_ids):
                raise ValidationError(
                    _("Schedule cannot be regenerated after posting."))
            entry.line_ids.unlink()
            vals_list = [{
                "entry_id": entry.id,
                "date_start": start,
                "date_end": end,
                "amount": amount,
            } for start, end, amount in entry._schedule_amounts()]
            if vals_list:
                self.env["prepaid.deferred.line"].create(vals_list)
            entry.state = "active"
        return True

    def _post_line(self, line):
        self.ensure_one()
        if line.state == "posted":
            return False
        journal = self.journal_id or self.env["account.journal"].search([
            ("type", "=", "general"),
            ("company_id", "=", self.company_id.id),
        ], limit=1)
        if not journal:
            raise ValidationError(
                _("No miscellaneous journal found for this company."))
        amount = line.amount
        if self.type == "prepaid":
            debit_account, credit_account = self.pl_account_id, self.balance_account_id
        else:
            debit_account, credit_account = self.balance_account_id, self.pl_account_id
        move = self.env["account.move"].create({
            "move_type": "entry",
            "journal_id": journal.id,
            "company_id": self.company_id.id,
            "date": line.date_end,
            "ref": "%s %s" % (self.name, line.date_end),
            "partner_id": self.partner_id.id if self.partner_id else False,
            "line_ids": [
                (0, 0, {
                    "account_id": debit_account.id,
                    "partner_id": self.partner_id.id if self.partner_id else False,
                    "debit": amount,
                }),
                (0, 0, {
                    "account_id": credit_account.id,
                    "partner_id": self.partner_id.id if self.partner_id else False,
                    "credit": amount,
                }),
            ],
        })
        move.action_post()
        line.write({"state": "posted", "move_id": move.id})
        return True

    def action_post_next(self):
        for entry in self:
            line = entry.line_ids.filtered(
                lambda l: l.state == "draft").sorted("date_start")[:1]
            if line:
                entry._post_line(line)
            entry._refresh_state()
        return True

    def action_post_due(self):
        today = fields.Date.context_today(self)
        for entry in self:
            for line in entry.line_ids.filtered(
                    lambda l: l.state == "draft" and l.date_end <= today):
                entry._post_line(line)
            entry._refresh_state()
        return True

    def _refresh_state(self):
        for entry in self:
            if entry.state == "cancelled":
                continue
            if entry.line_ids and all(l.state == "posted" for l in entry.line_ids):
                entry.state = "closed"
            elif entry.line_ids:
                entry.state = "active"
            else:
                entry.state = "draft"

    def action_cancel(self):
        for entry in self:
            if any(l.state == "posted" for l in entry.line_ids):
                raise ValidationError(
                    _("Entries with posted lines cannot be cancelled. "
                      "Reverse the posted journal entries instead."))
            entry.state = "cancelled"
        return True


class PrepaidDeferredLine(models.Model):
    _name = "prepaid.deferred.line"
    _description = "Prepaid / Deferred Schedule Line"
    _order = "entry_id, date_start"

    entry_id = fields.Many2one(
        "prepaid.deferred", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="entry_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="entry_id.currency_id", store=True, readonly=True)
    date_start = fields.Date(required=True)
    date_end = fields.Date(required=True)
    amount = fields.Monetary(currency_field="currency_id", required=True)
    state = fields.Selection(
        [("draft", "Draft"), ("posted", "Posted")], default="draft")
    move_id = fields.Many2one(
        "account.move", string="Journal Entry", readonly=True, copy=False)

# -*- coding: utf-8 -*-
import calendar
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SupplierRebateAgreement(models.Model):
    _name = "supplier.rebate.agreement"
    _description = "Supplier Rebate Agreement"
    _order = "partner_id, date_start desc"

    name = fields.Char(required=True)
    partner_id = fields.Many2one(
        "res.partner", string="Supplier", required=True,
        domain="[('supplier_rank', '>', 0)]")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    period_type = fields.Selection(
        [("monthly", "Monthly"), ("quarterly", "Quarterly"),
         ("annual", "Annual")],
        string="Accrual Period", default="annual", required=True)
    date_start = fields.Date(required=True, default=fields.Date.context_today)
    date_end = fields.Date()
    active = fields.Boolean(default=True)
    tier_ids = fields.One2many(
        "supplier.rebate.tier", "agreement_id", string="Rebate Tiers")
    accrual_ids = fields.One2many(
        "supplier.rebate.accrual", "agreement_id", string="Accruals")
    receivable_account_id = fields.Many2one(
        "account.account", string="Rebate Receivable Account",
        help="Balance-sheet account debited when posting the accrual "
             "(e.g. supplier debitors).")
    income_account_id = fields.Many2one(
        "account.account", string="Rebate Income Account",
        help="Account credited when posting the accrual (e.g. other income).")
    journal_id = fields.Many2one(
        "account.journal", string="Journal",
        domain="[('type', '=', 'general'), ('company_id', '=', company_id)]",
        help="Miscellaneous journal used for the accrual entry.")
    notes = fields.Text()

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for agreement in self:
            if agreement.date_end and agreement.date_end < agreement.date_start:
                raise ValidationError(_("End date must be after start date."))

    @api.constrains("tier_ids")
    def _check_tiers(self):
        for agreement in self:
            thresholds = agreement.tier_ids.mapped("threshold_amount")
            if len(thresholds) != len(set(thresholds)):
                raise ValidationError(
                    _("Duplicate rebate tier thresholds are not allowed."))

    def _tier_rate(self, base_amount):
        rate = 0.0
        for tier in self.tier_ids.sorted(key=lambda t: t.threshold_amount):
            if base_amount >= tier.threshold_amount:
                rate = tier.rebate_rate
        return rate

    def _period_containing(self, day):
        if self.period_type == "monthly":
            start = date(day.year, day.month, 1)
            end = date(day.year, day.month,
                       calendar.monthrange(day.year, day.month)[1])
        elif self.period_type == "quarterly":
            first_month = ((day.month - 1) // 3) * 3 + 1
            start = date(day.year, first_month, 1)
            end_month = first_month + 2
            end = date(day.year, end_month,
                       calendar.monthrange(day.year, end_month)[1])
        else:
            start = date(day.year, 1, 1)
            end = date(day.year, 12, 31)
        if self.date_start and start < self.date_start:
            start = self.date_start
        if self.date_end and end > self.date_end:
            end = self.date_end
        return start, end

    def action_compute_accrual(self):
        today = fields.Date.context_today(self)
        for agreement in self:
            start, end = agreement._period_containing(today)
            accrual = self.env["supplier.rebate.accrual"].search([
                ("agreement_id", "=", agreement.id),
                ("period_start", "=", start),
                ("period_end", "=", end),
            ], limit=1)
            if not accrual:
                accrual = self.env["supplier.rebate.accrual"].create({
                    "agreement_id": agreement.id,
                    "period_start": start,
                    "period_end": end,
                })
            accrual.action_recompute()
            return {
                "type": "ir.actions.act_window",
                "res_model": "supplier.rebate.accrual",
                "res_id": accrual.id,
                "view_mode": "form",
                "target": "current",
            }
        return True


class SupplierRebateTier(models.Model):
    _name = "supplier.rebate.tier"
    _description = "Supplier Rebate Tier"
    _order = "agreement_id, threshold_amount"

    agreement_id = fields.Many2one(
        "supplier.rebate.agreement", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="agreement_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="agreement_id.currency_id", store=True, readonly=True)
    threshold_amount = fields.Monetary(
        string="From Purchase Amount", currency_field="currency_id",
        required=True, default=0.0,
        help="Cumulative purchases (untaxed) from which this rate applies.")
    rebate_rate = fields.Float(
        string="Rebate (%)", default=0.0, required=True,
        help="Percentage of the period purchases granted as rebate.")

    @api.constrains("rebate_rate", "threshold_amount")
    def _check_values(self):
        for tier in self:
            if tier.rebate_rate < 0 or tier.rebate_rate > 100:
                raise ValidationError(_("Rebate rate must be between 0 and 100."))
            if tier.threshold_amount < 0:
                raise ValidationError(_("Threshold amount cannot be negative."))


class SupplierRebateAccrual(models.Model):
    _name = "supplier.rebate.accrual"
    _description = "Supplier Rebate Accrual"
    _order = "period_start desc, id desc"

    name = fields.Char(default=lambda self: _("Rebate accrual"))
    agreement_id = fields.Many2one(
        "supplier.rebate.agreement", required=True, ondelete="cascade")
    partner_id = fields.Many2one(
        related="agreement_id.partner_id", store=True, readonly=True)
    company_id = fields.Many2one(
        related="agreement_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="agreement_id.currency_id", store=True, readonly=True)
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    base_amount = fields.Monetary(
        string="Purchases Base", currency_field="currency_id", default=0.0,
        help="Untaxed total of posted vendor bills for the period.")
    rebate_rate = fields.Float(string="Rebate (%)", default=0.0)
    rebate_amount = fields.Monetary(
        string="Accrued Rebate", currency_field="currency_id",
        compute="_compute_rebate_amount", store=True)
    state = fields.Selection(
        [("draft", "Draft"), ("posted", "Posted"),
         ("cancelled", "Cancelled")],
        default="draft")
    move_id = fields.Many2one(
        "account.move", string="Journal Entry", readonly=True, copy=False)
    notes = fields.Text()

    @api.depends("base_amount", "rebate_rate")
    def _compute_rebate_amount(self):
        for accrual in self:
            accrual.rebate_amount = (accrual.base_amount or 0.0) * \
                (accrual.rebate_rate or 0.0) / 100.0

    @api.constrains("period_start", "period_end")
    def _check_period(self):
        for accrual in self:
            if accrual.period_end < accrual.period_start:
                raise ValidationError(_("Period end must be after period start."))

    def _bills_base(self):
        self.ensure_one()
        moves = self.env["account.move"].search([
            ("company_id", "=", self.company_id.id),
            ("partner_id", "=", self.partner_id.id),
            ("move_type", "=", "in_invoice"),
            ("state", "=", "posted"),
            ("invoice_date", ">=", self.period_start),
            ("invoice_date", "<=", self.period_end),
        ])
        return sum(moves.mapped("amount_untaxed"))

    @api.onchange("agreement_id", "period_start", "period_end")
    def _onchange_compute(self):
        for accrual in self:
            if not (accrual.agreement_id and accrual.period_start
                    and accrual.period_end):
                continue
            base = accrual._bills_base()
            accrual.base_amount = base
            accrual.rebate_rate = accrual.agreement_id._tier_rate(base)

    def action_recompute(self):
        for accrual in self:
            if accrual.state != "draft":
                raise ValidationError(
                    _("Only draft accruals can be recomputed."))
            base = accrual._bills_base()
            accrual.write({
                "base_amount": base,
                "rebate_rate": accrual.agreement_id._tier_rate(base),
            })
        return True

    def action_post_journal(self):
        for accrual in self:
            agreement = accrual.agreement_id
            if accrual.state != "draft":
                raise ValidationError(_("Only draft accruals can be posted."))
            if not accrual.rebate_amount:
                raise ValidationError(
                    _("Nothing to post: the accrued rebate is zero. "
                      "Recompute the accrual first."))
            if not agreement.receivable_account_id or not agreement.income_account_id:
                raise ValidationError(
                    _("Set the receivable and income accounts on the rebate "
                      "agreement before posting."))
            journal = agreement.journal_id or self.env["account.journal"].search([
                ("type", "=", "general"),
                ("company_id", "=", accrual.company_id.id),
            ], limit=1)
            if not journal:
                raise ValidationError(
                    _("No miscellaneous journal found for this company."))
            amount = accrual.rebate_amount
            partner = accrual.partner_id
            move = self.env["account.move"].create({
                "move_type": "entry",
                "journal_id": journal.id,
                "company_id": accrual.company_id.id,
                "date": accrual.period_end,
                "ref": "%s %s" % (agreement.name, accrual.period_start),
                "partner_id": partner.id,
                "line_ids": [
                    (0, 0, {
                        "account_id": agreement.receivable_account_id.id,
                        "partner_id": partner.id,
                        "debit": amount,
                    }),
                    (0, 0, {
                        "account_id": agreement.income_account_id.id,
                        "partner_id": partner.id,
                        "credit": amount,
                    }),
                ],
            })
            move.action_post()
            accrual.write({"state": "posted", "move_id": move.id})
        return True

    def action_cancel(self):
        for accrual in self:
            if accrual.state == "posted":
                raise ValidationError(
                    _("Posted accruals cannot be cancelled. Reverse the "
                      "journal entry instead."))
            accrual.state = "cancelled"
        return True

    def unlink(self):
        if any(accrual.state == "posted" for accrual in self):
            raise ValidationError(_("Posted accruals cannot be deleted."))
        return super().unlink()

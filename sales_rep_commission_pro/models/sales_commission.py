# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SalesCommissionRule(models.Model):
    _name = "sales.commission.rule"
    _description = "Sales Commission Rule"
    _order = "sequence, name"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    seller_id = fields.Many2one(
        "res.users", string="Salesperson", required=True,
        domain="[('share', '=', False)]")
    partner_id = fields.Many2one(
        "res.partner", string="Customer (optional)",
        help="Leave empty to apply to all customers of this salesperson.")
    product_id = fields.Many2one(
        "product.product", string="Product (optional)")
    category_id = fields.Many2one(
        "product.category", string="Product Category (optional)")
    rate = fields.Float(string="Commission (%)", required=True, default=0.0)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    @api.constrains("rate")
    def _check_rate(self):
        for rule in self:
            if rule.rate < 0 or rule.rate > 100:
                raise ValidationError(
                    _("Commission rate must be between 0 and 100."))

    def _score(self, partner, product):
        score = 0
        if self.partner_id and self.partner_id == partner:
            score += 4
        elif self.partner_id:
            return -1
        if self.product_id and self.product_id == product:
            score += 2
        elif self.product_id:
            return -1
        if self.category_id and product and self.category_id == product.categ_id:
            score += 1
        elif self.category_id:
            return -1
        return score


class SalesCommissionRun(models.Model):
    _name = "sales.commission.run"
    _description = "Sales Commission Run"
    _order = "date_start desc, id desc"

    name = fields.Char(
        required=True,
        default=lambda self: "Commission %s" % fields.Date.context_today(self))
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    date_start = fields.Date(required=True, default=fields.Date.context_today)
    date_end = fields.Date(required=True, default=fields.Date.context_today)
    state = fields.Selection(
        [("draft", "Draft"), ("validated", "Validated"), ("paid", "Paid")],
        default="draft")
    entry_ids = fields.One2many(
        "sales.commission.entry", "run_id", string="Entries")
    total_amount = fields.Monetary(
        string="Total Commission", currency_field="currency_id",
        compute="_compute_total", store=True)
    notes = fields.Text()

    @api.depends("entry_ids.commission_amount")
    def _compute_total(self):
        for run in self:
            run.total_amount = sum(run.entry_ids.mapped("commission_amount"))

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for run in self:
            if run.date_end < run.date_start:
                raise ValidationError(_("End date must be after start date."))

    def _find_rule(self, seller, partner, product):
        rules = self.env["sales.commission.rule"].search([
            ("seller_id", "=", seller.id),
            ("company_id", "=", self.company_id.id),
            ("active", "=", True),
        ])
        best, best_score = self.env["sales.commission.rule"], -1
        for rule in rules.sorted(key=lambda r: (r.sequence, r.id)):
            score = rule._score(partner, product)
            if score > best_score:
                best, best_score = rule, score
        return best if best_score >= 0 else self.env["sales.commission.rule"]

    def action_compute(self):
        for run in self:
            if run.state != "draft":
                raise ValidationError(
                    _("Only draft runs can be recomputed."))
            run.entry_ids.unlink()
            moves = self.env["account.move"].search([
                ("company_id", "=", run.company_id.id),
                ("move_type", "in", ["out_invoice", "out_refund"]),
                ("state", "=", "posted"),
                ("invoice_date", ">=", run.date_start),
                ("invoice_date", "<=", run.date_end),
                ("user_id", "!=", False),
            ])
            vals_list = []
            for move in moves:
                seller = move.user_id
                for line in move.invoice_line_ids.filtered(lambda l: l.product_id):
                    rule = run._find_rule(seller, move.partner_id, line.product_id)
                    if not rule:
                        continue
                    # Signed untaxed amount: credit positive on invoices,
                    # debit positive on refunds (negative commission).
                    base = (line.credit or 0.0) - (line.debit or 0.0)
                    if not base:
                        continue
                    vals_list.append({
                        "run_id": run.id,
                        "seller_id": seller.id,
                        "partner_id": move.partner_id.id,
                        "move_id": move.id,
                        "rule_id": rule.id,
                        "product_id": line.product_id.id,
                        "base_amount": base,
                        "rate": rule.rate,
                    })
            if vals_list:
                self.env["sales.commission.entry"].create(vals_list)
        return True

    def action_validate(self):
        for run in self:
            if run.state != "draft":
                raise ValidationError(_("Only draft runs can be validated."))
            if not run.entry_ids:
                raise ValidationError(
                    _("Compute the run first: it has no entries."))
            run.state = "validated"
        return True

    def action_mark_paid(self):
        for run in self:
            if run.state != "validated":
                raise ValidationError(
                    _("Only validated runs can be marked as paid."))
            run.state = "paid"
        return True


class SalesCommissionEntry(models.Model):
    _name = "sales.commission.entry"
    _description = "Sales Commission Entry"
    _order = "run_id, seller_id, id"

    run_id = fields.Many2one(
        "sales.commission.run", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="run_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="run_id.currency_id", store=True, readonly=True)
    seller_id = fields.Many2one("res.users", required=True)
    partner_id = fields.Many2one("res.partner", string="Customer")
    move_id = fields.Many2one("account.move", string="Invoice", required=True)
    rule_id = fields.Many2one("sales.commission.rule", string="Rule applied")
    product_id = fields.Many2one("product.product")
    base_amount = fields.Monetary(
        string="Commission Base", currency_field="currency_id")
    rate = fields.Float(string="Rate (%)")
    commission_amount = fields.Monetary(
        string="Commission", currency_field="currency_id",
        compute="_compute_commission", store=True)

    @api.depends("base_amount", "rate")
    def _compute_commission(self):
        for entry in self:
            entry.commission_amount = (entry.base_amount or 0.0) * \
                (entry.rate or 0.0) / 100.0

    def unlink(self):
        if any(entry.run_id.state != "draft" for entry in self):
            raise ValidationError(
                _("Entries of validated or paid runs cannot be deleted."))
        return super().unlink()

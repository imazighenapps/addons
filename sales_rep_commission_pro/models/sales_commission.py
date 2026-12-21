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
    rate = fields.Float(string="Commission (%)", required=True, default=0.0,
        help="Flat rate applied when the rule has no tiers below.")
    tier_ids = fields.One2many(
        "sales.commission.tier", "rule_id", string="Marginal Tiers",
        help="Optional marginal brackets: each rate applies to the portion "
             "of the cumulative amount between its threshold and the next "
             "tier. Add a tier from 0 for the first bracket.")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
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


class SalesCommissionTier(models.Model):
    _name = "sales.commission.tier"
    _description = "Sales Commission Tier"
    _order = "rule_id, from_amount, sequence"

    rule_id = fields.Many2one(
        "sales.commission.rule", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="rule_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="rule_id.currency_id", store=True, readonly=True)
    sequence = fields.Integer(default=10)
    from_amount = fields.Monetary(
        string="From Cumulative Amount", currency_field="currency_id",
        required=True, default=0.0,
        help="Cumulative invoiced base from which this rate applies.")
    rate = fields.Float(string="Rate (%)", required=True, default=0.0)

    @api.constrains("rate", "from_amount")
    def _check_values(self):
        for tier in self:
            if tier.rate < 0 or tier.rate > 100:
                raise ValidationError(
                    _("Commission rate must be between 0 and 100."))
            if tier.from_amount < 0:
                raise ValidationError(_("Tier threshold cannot be negative."))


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

    def _marginal_commission(self, rule, cum_before, base):
        tiers = rule.tier_ids.sorted(
            key=lambda t: (t.from_amount, t.sequence, t.id))
        if not tiers:
            return base * rule.rate / 100.0, rule.rate
        if base < 0:
            applicable = tiers[0]
            for tier in tiers:
                if cum_before >= tier.from_amount:
                    applicable = tier
            return base * applicable.rate / 100.0, applicable.rate
        amount = 0.0
        remaining = base
        pos = cum_before
        if pos < tiers[0].from_amount:
            skip = min(remaining, tiers[0].from_amount - pos)
            remaining -= skip
            pos += skip
        for i, tier in enumerate(tiers):
            if remaining <= 0:
                break
            if pos < tier.from_amount:
                continue
            upper = tiers[i + 1].from_amount if i + 1 < len(tiers) else None
            taxable = remaining if upper is None else min(
                remaining, max(0.0, upper - pos))
            amount += taxable * tier.rate / 100.0
            remaining -= taxable
            pos += taxable
        effective_rate = amount * 100.0 / base if base else 0.0
        return amount, effective_rate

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
            moves = moves.sorted(
                key=lambda m: (m.invoice_date.isoformat() if m.invoice_date else "", m.id))
            vals_list = []
            cumulative = {}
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
                    key = (seller.id, rule.id)
                    cum_before = cumulative.get(key, 0.0)
                    _amount, effective_rate = run._marginal_commission(
                        rule, cum_before, base)
                    cumulative[key] = max(0.0, cum_before + base)
                    vals_list.append({
                        "run_id": run.id,
                        "seller_id": seller.id,
                        "partner_id": move.partner_id.id,
                        "move_id": move.id,
                        "rule_id": rule.id,
                        "product_id": line.product_id.id,
                        "base_amount": base,
                        "rate": effective_rate,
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

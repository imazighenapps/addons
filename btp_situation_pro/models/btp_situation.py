# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class BtpContract(models.Model):
    _name = "btp.contract"
    _description = "Construction Contract (DPGF)"
    _order = "date_start desc, id desc"

    name = fields.Char(required=True, help="Contract name or site name.")
    reference = fields.Char(string="Contract Reference")
    partner_id = fields.Many2one(
        "res.partner", string="Customer", required=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    date_start = fields.Date(default=fields.Date.context_today)
    date_end = fields.Date()
    retention_rate = fields.Float(
        string="Retention Rate (%)", default=5.0,
        help="Guarantee retention applied to each progress billing "
             "(situation), e.g. 5%.")
    state = fields.Selection(
        [("draft", "Draft"), ("active", "Active"),
         ("completed", "Completed"), ("cancelled", "Cancelled")],
        default="draft", required=True)
    line_ids = fields.One2many(
        "btp.contract.line", "contract_id", string="Contract Lines (DPGF)")
    situation_ids = fields.One2many(
        "btp.situation", "contract_id", string="Progress Billings")
    amount_total = fields.Monetary(
        string="Contract Amount", currency_field="currency_id",
        compute="_compute_total", store=True)
    notes = fields.Text()

    @api.depends("line_ids.subtotal")
    def _compute_total(self):
        for contract in self:
            contract.amount_total = sum(contract.line_ids.mapped("subtotal"))

    @api.constrains("retention_rate")
    def _check_retention(self):
        for contract in self:
            if contract.retention_rate < 0 or contract.retention_rate > 100:
                raise ValidationError(
                    _("Retention rate must be between 0 and 100."))

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for contract in self:
            if contract.date_end and contract.date_end < contract.date_start:
                raise ValidationError(_("End date must be after start date."))


class BtpContractLine(models.Model):
    _name = "btp.contract.line"
    _description = "Contract Line (DPGF)"
    _order = "contract_id, sequence, id"

    contract_id = fields.Many2one(
        "btp.contract", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="contract_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="contract_id.currency_id", store=True, readonly=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True, string="Designation")
    quantity = fields.Float(default=1.0, required=True)
    unit = fields.Char(string="Unit", help="e.g. m2, ml, unit, lump sum.")
    unit_price = fields.Monetary(
        string="Unit Price", currency_field="currency_id", required=True)
    subtotal = fields.Monetary(
        string="Subtotal", currency_field="currency_id",
        compute="_compute_subtotal", store=True)
    tax_ids = fields.Many2many(
        "account.tax", string="Taxes",
        domain="[('company_id', '=', company_id)]")

    @api.depends("quantity", "unit_price")
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = (line.quantity or 0.0) * (line.unit_price or 0.0)


class BtpSituation(models.Model):
    _name = "btp.situation"
    _description = "Progress Billing (Situation de Travaux)"
    _order = "date_to desc, id desc"

    name = fields.Char(required=True)
    contract_id = fields.Many2one(
        "btp.contract", string="Contract", required=True, ondelete="cascade")
    partner_id = fields.Many2one(
        related="contract_id.partner_id", store=True, readonly=True)
    company_id = fields.Many2one(
        related="contract_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="contract_id.currency_id", store=True, readonly=True)
    date_from = fields.Date(required=True, default=fields.Date.context_today)
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    state = fields.Selection(
        [("draft", "Draft"), ("validated", "Validated"),
         ("invoiced", "Invoiced"), ("cancelled", "Cancelled")],
        default="draft", required=True)
    line_ids = fields.One2many(
        "btp.situation.line", "situation_id", string="Lines")
    advance_deduction = fields.Monetary(
        string="Advance Deduction", currency_field="currency_id", default=0.0,
        help="Advance already paid to deduct from this situation, untaxed.")
    gross_period = fields.Monetary(
        string="Work Done This Period", currency_field="currency_id",
        compute="_compute_totals", store=True)
    gross_cumulative = fields.Monetary(
        string="Cumulative Work Done", currency_field="currency_id",
        compute="_compute_totals", store=True)
    retention_amount = fields.Monetary(
        string="Guarantee Retention", currency_field="currency_id",
        compute="_compute_totals", store=True)
    net_amount = fields.Monetary(
        string="Net Amount (Untaxed)", currency_field="currency_id",
        compute="_compute_totals", store=True)
    invoice_id = fields.Many2one(
        "account.move", string="Customer Invoice", readonly=True, copy=False)
    notes = fields.Text()

    @api.depends("line_ids.amount_period", "line_ids.amount_cumulative",
                 "contract_id.retention_rate", "advance_deduction")
    def _compute_totals(self):
        for situation in self:
            situation.gross_period = sum(situation.line_ids.mapped("amount_period"))
            situation.gross_cumulative = sum(
                situation.line_ids.mapped("amount_cumulative"))
            rate = situation.contract_id.retention_rate or 0.0
            situation.retention_amount = situation.gross_period * rate / 100.0
            situation.net_amount = situation.gross_period \
                - situation.retention_amount \
                - (situation.advance_deduction or 0.0)

    @api.constrains("date_from", "date_to", "advance_deduction")
    def _check_values(self):
        for situation in self:
            if situation.date_to < situation.date_from:
                raise ValidationError(_("End date must be after start date."))
            if situation.advance_deduction < 0:
                raise ValidationError(_("Advance deduction cannot be negative."))

    def _previous_cumulative(self, contract_line):
        self.ensure_one()
        previous = self.contract_id.situation_ids.filtered(
            lambda s: s.state in ("validated", "invoiced")
            and s.id != self.id
            and (s.date_to < self.date_to
                 or (s.date_to == self.date_to and s.id < self.id)))
        if not previous:
            return 0.0
        last = previous.sorted(key=lambda s: (s.date_to, s.id))[-1]
        match = last.line_ids.filtered(
            lambda l: l.contract_line_id == contract_line)
        return match.quantity_cumulative if match else 0.0

    def action_generate_lines(self):
        for situation in self:
            if situation.line_ids:
                raise ValidationError(
                    _("Lines already exist for this progress billing."))
            if not situation.contract_id.line_ids:
                raise ValidationError(
                    _("The contract has no lines (DPGF). Add contract lines first."))
            vals_list = []
            for cline in situation.contract_id.line_ids:
                vals_list.append({
                    "situation_id": situation.id,
                    "contract_line_id": cline.id,
                    "name": cline.name,
                    "quantity_cumulative": situation._previous_cumulative(cline),
                })
            if vals_list:
                self.env["btp.situation.line"].create(vals_list)
        return True

    def action_validate(self):
        for situation in self:
            if situation.state != "draft":
                raise ValidationError(_("Only draft progress billings can be validated."))
            for line in situation.line_ids:
                if line.quantity_cumulative < 0:
                    raise ValidationError(
                        _("Cumulative quantities cannot be negative."))
                if line.quantity_cumulative < line.quantity_previously_billed:
                    raise ValidationError(
                        _("Cumulative quantity for '%s' (%s) is lower than "
                          "the previously billed quantity (%s).")
                        % (line.name, line.quantity_cumulative,
                           line.quantity_previously_billed))
            situation.state = "validated"
        return True

    def action_create_invoice(self):
        for situation in self:
            if situation.state != "validated":
                raise ValidationError(
                    _("Validate the progress billing before creating the invoice."))
            if situation.invoice_id:
                raise ValidationError(
                    _("An invoice has already been created for this situation."))
            if not situation.line_ids:
                raise ValidationError(
                    _("Generate lines before creating the invoice."))
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", situation.company_id.id),
            ], limit=1)
            if not journal:
                raise ValidationError(
                    _("No sales journal found for this company."))
            invoice_lines = []
            for line in situation.line_ids.sorted(key=lambda l: l.contract_line_id.sequence):
                if not line.amount_period:
                    continue
                invoice_lines.append((0, 0, {
                    "name": "%s - %s (%s)" % (
                        line.name, situation.contract_id.name, situation.name),
                    "quantity": 1.0,
                    "price_unit": round(line.amount_period, 2),
                    "tax_ids": [(6, 0, line.contract_line_id.tax_ids.ids)],
                }))
            if situation.retention_amount:
                invoice_lines.append((0, 0, {
                    "name": _("Guarantee retention (%s%%) - withheld") % (
                        situation.contract_id.retention_rate,),
                    "quantity": 1.0,
                    "price_unit": round(-situation.retention_amount, 2),
                }))
            if situation.advance_deduction:
                invoice_lines.append((0, 0, {
                    "name": _("Advance already paid - deducted"),
                    "quantity": 1.0,
                    "price_unit": round(-situation.advance_deduction, 2),
                }))
            if not invoice_lines:
                raise ValidationError(
                    _("Nothing to invoice: this period amount is zero."))
            move = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": situation.partner_id.id,
                "journal_id": journal.id,
                "company_id": situation.company_id.id,
                "currency_id": situation.currency_id.id,
                "invoice_date": situation.date_to,
                "invoice_line_ids": invoice_lines,
                "ref": situation.name,
            })
            situation.write({"state": "invoiced", "invoice_id": move.id})
        return True

    def action_cancel(self):
        for situation in self:
            if situation.state == "invoiced":
                raise ValidationError(
                    _("Invoiced progress billings cannot be cancelled."))
            situation.state = "cancelled"
        return True


class BtpSituationLine(models.Model):
    _name = "btp.situation.line"
    _description = "Progress Billing Line"
    _order = "situation_id, contract_line_id"

    situation_id = fields.Many2one(
        "btp.situation", required=True, ondelete="cascade")
    company_id = fields.Many2one(
        related="situation_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(
        related="situation_id.currency_id", store=True, readonly=True)
    contract_line_id = fields.Many2one(
        "btp.contract.line", string="Contract Line", required=True)
    name = fields.Char(required=True)
    unit_price = fields.Monetary(
        related="contract_line_id.unit_price", currency_field="currency_id",
        readonly=True)
    quantity_cumulative = fields.Float(
        string="Cumulative Quantity", default=0.0, required=True,
        help="Executed quantity from the start of the contract, "
             "at the date of this progress billing.")
    quantity_previously_billed = fields.Float(
        string="Previously Billed", compute="_compute_quantities")
    quantity_period = fields.Float(
        string="Quantity This Period", compute="_compute_quantities")
    amount_period = fields.Monetary(
        string="Amount This Period", currency_field="currency_id",
        compute="_compute_amounts")
    amount_cumulative = fields.Monetary(
        string="Cumulative Amount", currency_field="currency_id",
        compute="_compute_amounts")

    @api.depends("situation_id.contract_id", "situation_id.date_to",
                 "situation_id.state", "contract_line_id")
    def _compute_quantities(self):
        for line in self:
            previous = line.situation_id._previous_cumulative(line.contract_line_id)
            line.quantity_previously_billed = previous
            line.quantity_period = (line.quantity_cumulative or 0.0) - previous

    @api.depends("quantity_period", "quantity_cumulative", "unit_price")
    def _compute_amounts(self):
        for line in self:
            price = line.unit_price or 0.0
            line.amount_period = (line.quantity_period or 0.0) * price
            line.amount_cumulative = (line.quantity_cumulative or 0.0) * price

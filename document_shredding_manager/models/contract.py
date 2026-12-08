# -*- coding: utf-8 -*-
import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class ShredContract(models.Model):
    _name = "shred.contract"
    _description = "Shredding Service Contract"
    _order = "date_start desc, id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Contract Ref", default=lambda self: _("New"),
        copy=False, readonly=True, index=True)
    partner_id = fields.Many2one(
        "res.partner", string="Client", required=True,
        ondelete="restrict", check_company=True, tracking=True)
    date_start = fields.Date(
        string="Start Date", required=True, tracking=True)
    date_end = fields.Date(string="End Date", required=True, tracking=True)
    state = fields.Selection(
        [("draft", "Draft"), ("active", "Active"),
         ("expired", "Expired"), ("cancelled", "Cancelled")],
        string="State", default="draft", required=True,
        copy=False, tracking=True, index=True)
    line_ids = fields.One2many(
        "shred.contract.line", "contract_id", string="Contract Lines")
    notes = fields.Text(string="Notes")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        index=True)
    currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id",
        store=True, readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("shred.contract")
                    or _("New"))
        return super().create(vals_list)

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for contract in self:
            if contract.date_start and contract.date_end \
                    and contract.date_end < contract.date_start:
                raise ValidationError(_(
                    "The contract end date cannot be before its start date."))

    def action_activate(self):
        for contract in self:
            if contract.state != "draft":
                raise UserError(_(
                    "Only a draft contract can be activated."))
            contract.state = "active"
        return True

    def action_cancel(self):
        for contract in self:
            if contract.state == "cancelled":
                raise UserError(_(
                    "This contract is already cancelled."))
            contract.state = "cancelled"
        return True

    # ------------------------------------------------------------------
    # Monthly invoicing (cron, run on the 1st)
    # ------------------------------------------------------------------
    @api.model
    def cron_monthly_invoicing(self):
        """Create one draft invoice per client for the previous month.

        Period = previous calendar month relative to today. One invoice
        per partner with an active contract (origin = main contract
        name): one rental line per contract line, plus one collection
        line for all the partner collections of the period. When a
        contract has several lines, every collection of the period is
        billed at the collection price of the FIRST line of the main
        contract (documented simplification).

        Idempotent per period: a partner is skipped when a draft or
        posted out invoice already exists for that partner with the
        main contract name in its origin and an invoice date inside
        the previous month.
        """
        today = fields.Date.context_today(self)
        first_of_month = today.replace(day=1)
        prev_month_end = first_of_month - timedelta(days=1)
        prev_month_start = prev_month_end.replace(day=1)

        contracts = self.search(
            [("state", "=", "active")], order="date_start, id")
        contracts_by_partner = {}
        for contract in contracts:
            contracts_by_partner.setdefault(
                contract.partner_id.id, contract)

        for partner_id, contract in contracts_by_partner.items():
            if not contract.line_ids:
                continue
            existing = self.env["account.move"].search([
                ("partner_id", "=", partner_id),
                ("move_type", "=", "out_invoice"),
                ("invoice_origin", "like", "%" + contract.name + "%"),
                ("invoice_date", ">=", prev_month_start),
                ("invoice_date", "<=", prev_month_end),
            ], limit=1)
            if existing:
                continue
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", contract.company_id.id),
            ], limit=1)
            if not journal:
                _logger.warning(
                    "Shredding invoicing: no sales journal for company %s, "
                    "skipping partner %s.",
                    contract.company_id.display_name,
                    contract.partner_id.display_name)
                continue

            lines = []
            for line in contract.line_ids:
                lines.append(fields.Command.create({
                    "name": _("Shredding container rental (%s) - %s") % (
                        line.container_type, contract.name),
                    "quantity": line.quantity,
                    "price_unit": line.rental_price_monthly,
                }))
            collection_count = self.env["shred.collection"].search_count([
                ("service_point_id.partner_id", "=", partner_id),
                ("scheduled_date", ">=", prev_month_start),
                ("scheduled_date", "<=", prev_month_end),
                ("status", "in", ("collected", "received", "destroyed")),
            ])
            if collection_count:
                first_line = contract.line_ids[0]
                lines.append(fields.Command.create({
                    "name": _("Document collections - %s") % (
                        contract.name,),
                    "quantity": collection_count,
                    "price_unit": first_line.collection_price,
                }))
            self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": partner_id,
                "journal_id": journal.id,
                "company_id": contract.company_id.id,
                "invoice_date": prev_month_end,
                "invoice_origin": contract.name,
                "invoice_line_ids": lines,
            })
        return True


class ShredContractLine(models.Model):
    _name = "shred.contract.line"
    _description = "Shredding Contract Line"
    _order = "id"

    contract_id = fields.Many2one(
        "shred.contract", string="Contract", required=True,
        ondelete="cascade", check_company=True)
    container_type = fields.Selection(
        [("console", "Console"), ("bin", "Bin"),
         ("sack_frame", "Sack Frame")],
        string="Container Type", required=True)
    quantity = fields.Integer(string="Quantity", required=True, default=1)
    rental_price_monthly = fields.Monetary(
        string="Monthly Rental Price", required=True,
        currency_field="currency_id")
    collection_price = fields.Monetary(
        string="Collection Price", required=True,
        currency_field="currency_id")
    currency_id = fields.Many2one(
        "res.currency", related="contract_id.currency_id",
        store=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", related="contract_id.company_id",
        store=True, readonly=True)

    @api.constrains("quantity")
    def _check_quantity(self):
        for line in self:
            if line.quantity is not False and line.quantity <= 0:
                raise ValidationError(_(
                    "The contract line quantity must be positive."))

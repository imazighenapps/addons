# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    quote_lost_reason_id = fields.Many2one(
        "quote.lost.reason", string="Lost Reason", copy=False, tracking=True
    )
    quote_lost_note = fields.Text(string="Lost Note", copy=False)
    quote_lost_date = fields.Date(string="Lost Date", copy=False)
    quote_followup_date = fields.Date(string="Next Follow-up", copy=False, tracking=True)
    quote_win_state = fields.Selection(
        [("open", "Open"), ("won", "Won"), ("lost", "Lost")],
        string="Win/Loss",
        compute="_compute_quote_win_state",
        store=True,
        index=True,
    )

    @api.depends("state", "quote_lost_reason_id")
    def _compute_quote_win_state(self):
        for order in self:
            if order.state in ("sale", "done"):
                order.quote_win_state = "won"
            elif order.state == "cancel" and order.quote_lost_reason_id:
                order.quote_win_state = "lost"
            elif order.state == "cancel":
                order.quote_win_state = "lost"
            else:
                order.quote_win_state = "open"

    def action_mark_quote_lost(self):
        for order in self:
            if not order.quote_lost_reason_id:
                raise UserError(_("Please set a lost reason before marking the quotation as lost."))
            vals = {"quote_lost_date": fields.Date.context_today(order)}
            if order.state not in ("cancel",):
                # keep it simple: cancel quotation to mark lost in standard flow
                order.action_cancel()
            order.write(vals)
        return True

    def action_schedule_followup(self):
        for order in self:
            if not order.quote_followup_date:
                order.quote_followup_date = fields.Date.context_today(order) + timedelta(days=3)
        return True

# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class VenueBookingDashboard(models.Model):
    _inherit = "venue.booking"

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        now = fields.Datetime.now()
        company = self.env.company
        spaces = self.env["venue.space"].search([
            ("company_id", "=", company.id)])

        def count(state):
            return self.search_count([
                ("company_id", "=", company.id),
                ("state", "=", state)])

        def short(booking):
            return {
                "id": booking.id,
                "name": booking.name,
                "title": booking.event_title or booking.name,
                "spaces": ", ".join(booking.space_ids.mapped("name")[:2]),
                "customer": booking.customer_id.name or "",
                "guests": booking.guest_expected or 0,
                "total": booking.amount_total,
            }

        upcoming = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "confirmed"),
            ("event_start", ">=", now),
        ], order="event_start")
        holds_expiring = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "draft"),
            ("hold_expiry", "!=", False),
            ("hold_expiry", "<=", now + timedelta(days=2)),
        ], order="hold_expiry")
        milestones_due = self.env["venue.milestone"].search([
            ("paid", "=", False),
            ("due_date", "!=", False),
            ("due_date", "<=", today + timedelta(days=14)),
            ("booking_id.company_id", "=", company.id),
            ("booking_id.state", "in", ["confirmed", "completed"]),
        ], order="due_date")

        invoiced = self.env["account.move"].search([
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("invoice_date", ">=", month_start),
            ("invoice_origin", "like", "VEN/%"),
        ])

        activity = []
        for offset in range(13, -1, -1):
            day = today - timedelta(days=offset)
            day_count = self.search_count([
                ("company_id", "=", company.id),
                ("event_start", ">=", fields.Datetime.to_string(day)),
                ("event_start", "<",
                 fields.Datetime.to_string(day + timedelta(days=1))),
                ("state", "!=", "cancelled"),
            ])
            activity.append({"label": day.strftime("%d/%m"), "count": day_count})

        next30 = self.search_count([
            ("company_id", "=", company.id),
            ("state", "in", ["draft", "confirmed"]),
            ("event_start", ">=", now),
            ("event_start", "<", now + timedelta(days=30)),
        ])

        return {
            "company": company.name or "",
            "date": today.isoformat(),
            "spaces_total": len(spaces),
            "counts": {
                "draft": count("draft"),
                "confirmed": count("confirmed"),
                "completed": count("completed"),
                "invoiced": count("invoiced"),
            },
            "events_next30": next30,
            "revenue_month": sum(invoiced.mapped("amount_total")),
            "upcoming": [short(b) for b in upcoming[:8]],
            "holds_expiring": [short(b) for b in holds_expiring[:8]],
            "milestones_due": [{
                "id": m.id,
                "label": m.label,
                "amount": m.amount,
                "due": m.due_date.isoformat() if m.due_date else "",
                "booking": m.booking_id.name,
                "customer": m.booking_id.customer_id.name or "",
            } for m in milestones_due[:8]],
            "milestones_due_total": sum(milestones_due.mapped("amount")),
            "activity": activity,
            "currency": company.currency_id.name or "",
        }

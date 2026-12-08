# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class CookingSessionDashboard(models.Model):
    _inherit = "cooking.session"

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        now = fields.Datetime.now()
        company = self.env.company

        def count(state):
            return self.search_count([
                ("company_id", "=", company.id),
                ("state", "=", state)])

        upcoming = self.search([
            ("company_id", "=", company.id),
            ("state", "in", ["draft", "confirmed"]),
            ("date_start", ">=", now),
        ], order="date_start")

        def short(session):
            return {
                "id": session.id,
                "name": session.name,
                "course": session.course_id.name or "",
                "chef": session.chef_id.name or "",
                "booked": session.seats_booked,
                "total_seats": session.seats_total,
                "fill": round(session.fill_rate or 0.0),
            }

        almost_full = upcoming.filtered(lambda s: (s.fill_rate or 0) >= 80)

        invoice_regs = self.env["cooking.registration"].search([
            ("company_id", "=", company.id),
            ("invoice_id", "!=", False),
            ("invoice_id.invoice_date", ">=", month_start),
        ])
        revenue = sum(invoice_regs.mapped("invoice_id.amount_total"))

        waitlist_regs = self.env["cooking.registration"].search([
            ("company_id", "=", company.id),
            ("state", "=", "waitlist"),
            ("session_id.date_start", ">=", now),
        ], order="create_date")
        allergy_regs = self.env["cooking.registration"].search([
            ("company_id", "=", company.id),
            ("state", "in", ["booked", "attended"]),
            ("dietary_notes", "!=", False),
            ("session_id.date_start", ">=", now),
            ("session_id.state", "in", ["draft", "confirmed"]),
        ], order="session_id, create_date")

        activity = []
        for offset in range(13, -1, -1):
            day = today - timedelta(days=offset)
            activity.append({
                "label": day.strftime("%d/%m"),
                "count": self.search_count([
                    ("company_id", "=", company.id),
                    ("date_start", ">=", fields.Datetime.to_string(day)),
                    ("date_start", "<",
                     fields.Datetime.to_string(day + timedelta(days=1))),
                    ("state", "!=", "cancelled"),
                ]),
            })

        return {
            "company": company.name or "",
            "date": today.isoformat(),
            "counts": {
                "draft": count("draft"),
                "confirmed": count("confirmed"),
                "completed": count("completed"),
            },
            "upcoming_count": len(upcoming),
            "waitlist_count": len(waitlist_regs),
            "allergy_count": len(allergy_regs),
            "revenue_month": revenue,
            "upcoming": [short(s) for s in upcoming[:8]],
            "almost_full": [short(s) for s in almost_full[:5]],
            "allergy_alerts": [{
                "id": r.id,
                "participant": r.participant_name or r.partner_id.name or "",
                "dietary": r.dietary_notes or "",
                "session": r.session_id.name,
            } for r in allergy_regs[:8]],
            "activity": activity,
            "currency": company.currency_id.name or "",
        }

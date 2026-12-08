# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class DogSessionDashboard(models.Model):
    _inherit = "dog.session"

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
                "trainer": session.trainer_id.name or "",
                "booked": session.seats_booked,
                "total_seats": session.seats_total,
                "fill": round(session.fill_rate or 0.0),
            }

        almost_full = upcoming.filtered(lambda s: (s.fill_rate or 0) >= 80)

        dogs = self.env["dog.dog"].search([
            ("company_id", "=", company.id)])
        vaccination_due = dogs.filtered(lambda d: (
            d.vaccination_expiry
            and today <= d.vaccination_expiry <= today + timedelta(days=30)))

        stays = self.env["dog.stay"].search([
            ("company_id", "=", company.id),
            ("state", "=", "ongoing"),
        ], order="date_end")

        reactivity_regs = self.env["dog.registration"].search([
            ("company_id", "=", company.id),
            ("state", "in", ["booked", "attended"]),
            ("session_id.date_start", ">=", now),
            ("session_id.state", "in", ["draft", "confirmed"]),
        ], order="session_id")
        alert_regs = reactivity_regs.filtered(
            lambda r: r.dog_id.reactivity_level in ("moderate", "high")
            or r.dog_id.muzzle_required)

        invoice_regs = self.env["dog.registration"].search([
            ("company_id", "=", company.id),
            ("invoice_id", "!=", False),
            ("invoice_id.invoice_date", ">=", month_start),
        ])
        invoice_stays = self.env["dog.stay"].search([
            ("company_id", "=", company.id),
            ("invoice_id", "!=", False),
            ("invoice_id.invoice_date", ">=", month_start),
        ])
        revenue = sum(invoice_regs.mapped("invoice_id.amount_total")) \
            + sum(invoice_stays.mapped("invoice_id.amount_total"))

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
            "dogs_total": len(dogs),
            "upcoming_count": len(upcoming),
            "waitlist_count": self.env["dog.registration"].search_count([
                ("company_id", "=", company.id),
                ("state", "=", "waitlist"),
            ]),
            "vaccination_due_count": len(vaccination_due),
            "revenue_month": revenue,
            "upcoming": [short(s) for s in upcoming[:8]],
            "almost_full": [short(s) for s in almost_full[:5]],
            "vaccination_due": [{
                "id": d.id,
                "name": d.name,
                "owner": d.owner_id.name or "",
                "due": d.vaccination_expiry.isoformat() if d.vaccination_expiry else "",
            } for d in vaccination_due[:8]],
            "current_stays": [{
                "id": s.id,
                "dog": s.dog_id.name or "",
                "owner": s.owner_id.name or "",
                "end": s.date_end.isoformat() if s.date_end else "",
                "progress": round(s.progress or 0.0),
            } for s in stays[:8]],
            "reactivity_alerts": [{
                "id": r.id,
                "dog": r.dog_id.name or "",
                "level": r.dog_id.reactivity_level or "",
                "session": r.session_id.name,
            } for r in alert_regs[:8]],
            "activity": activity,
            "currency": company.currency_id.name or "",
        }

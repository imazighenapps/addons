# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class GarageRepairOrderDashboard(models.Model):
    _inherit = "garage.repair.order"

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        company = self.env.company

        def count(state):
            return self.search_count([
                ("company_id", "=", company.id),
                ("state", "=", state),
            ])

        def short(order):
            return {
                "id": order.id,
                "name": order.name,
                "plate": order.plate or "",
                "vehicle": "%s %s" % (order.make or "", order.model or ""),
                "customer": order.customer_id.name or "",
                "technician": order.technician_id.name or "",
                "total": order.amount_total,
                "since": (fields.Datetime.now() - order.date_checkin).days
                if order.date_checkin else 0,
            }

        ready = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "ready"),
        ], order="ready_date")
        pending_estimates = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "estimate"),
        ], order="estimate_sent_date")
        in_workshop = self.search([
            ("company_id", "=", company.id),
            ("state", "in", ["approved", "repair", "quality"]),
        ], order="date_checkin")

        delivered_month = self.search([
            ("company_id", "=", company.id),
            ("state", "in", ["delivered", "invoiced"]),
            ("delivered_date", ">=", fields.Datetime.to_string(month_start)),
        ])
        invoiced = self.env["account.move"].search([
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("invoice_date", ">=", month_start),
            ("invoice_origin", "like", "RO/"),
        ])

        activity = []
        for offset in range(13, -1, -1):
            day = today - timedelta(days=offset)
            day_orders = self.search_count([
                ("company_id", "=", company.id),
                ("date_checkin", ">=", fields.Datetime.to_string(day)),
                ("date_checkin", "<",
                 fields.Datetime.to_string(day + timedelta(days=1))),
            ])
            activity.append({
                "label": day.strftime("%d/%m"),
                "count": day_orders,
            })

        durations = self.search([
            ("company_id", "=", company.id),
            ("duration_hours", ">", 0),
        ], limit=50).mapped("duration_hours")
        avg_duration = sum(durations) / len(durations) if durations else 0.0

        technicians = {}
        for order in in_workshop:
            name = order.technician_id.name or "—"
            technicians[name] = technicians.get(name, 0) + 1

        return {
            "company": company.name or "",
            "date": today.isoformat(),
            "counts": {
                "checked_in": count("draft"),
                "inspection": count("inspection"),
                "estimate": count("estimate"),
                "approved": count("approved"),
                "repair": count("repair"),
                "quality": count("quality"),
                "ready": count("ready"),
            },
            "workshop_count": len(in_workshop),
            "delivered_month": len(delivered_month),
            "revenue_month": sum(invoiced.mapped("amount_total")),
            "avg_duration": avg_duration,
            "ready": [short(order) for order in ready[:8]],
            "pending_estimates": [{
                **short(order),
                "waiting_days": max(0, (fields.Datetime.now()
                                        - order.estimate_sent_date).days)
                if order.estimate_sent_date else 0,
            } for order in pending_estimates[:8]],
            "activity": activity,
            "technicians": [
                {"name": name, "count": value}
                for name, value in sorted(
                    technicians.items(), key=lambda item: -item[1])
            ][:6],
            "currency": company.currency_id.name or "",
        }

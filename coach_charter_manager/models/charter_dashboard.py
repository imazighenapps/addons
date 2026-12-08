# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class CharterTripDashboard(models.Model):
    _inherit = "charter.trip"

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        now = fields.Datetime.now()
        company = self.env.company
        vehicles = self.env["charter.vehicle"].search([
            ("company_id", "=", company.id)])
        available = vehicles.filtered(lambda v: v.status == "available")
        on_trip = vehicles.filtered(lambda v: v.status == "on_trip")
        maintenance = vehicles.filtered(lambda v: (
            (v.inspection_expiry
             and v.inspection_expiry <= today + timedelta(days=30))
            or (v.tachograph_expiry
                and v.tachograph_expiry <= today + timedelta(days=30))
            or (v.insurance_expiry
                and v.insurance_expiry <= today + timedelta(days=30))
            or v.status in ("maintenance", "out_of_service")))

        def count(state):
            return self.search_count([
                ("company_id", "=", company.id),
                ("state", "=", state)])

        def short(trip):
            return {
                "id": trip.id,
                "name": trip.name,
                "title": trip.trip_title or trip.name,
                "vehicle": trip.vehicle_id.plate or "",
                "driver": trip.driver_id.name or "",
                "customer": trip.customer_id.name or "",
                "passengers": trip.passengers or 0,
                "total": trip.amount_total,
            }

        trips_today = self.search([
            ("company_id", "=", company.id),
            ("state", "in", ["confirmed", "in_progress"]),
            ("date_start", ">=", fields.Datetime.to_string(today)),
            ("date_start", "<",
             fields.Datetime.to_string(today + timedelta(days=1))),
        ], order="date_start")
        quotes = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "draft"),
            ("quote_reminder_sent", "=", True),
        ], order="create_date")

        invoiced = self.env["account.move"].search([
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("invoice_date", ">=", month_start),
            ("invoice_origin", "like", "COACH/%"),
        ])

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

        drivers = self.env["charter.driver"].search([
            ("company_id", "=", company.id)])
        licence_due = drivers.filtered(lambda d: (
            d.licence_expiry
            and today <= d.licence_expiry <= today + timedelta(days=90)))

        return {
            "company": company.name or "",
            "date": today.isoformat(),
            "fleet_total": len(vehicles),
            "available": len(available),
            "on_trip": len(on_trip),
            "counts": {
                "draft": count("draft"),
                "confirmed": count("confirmed"),
                "in_progress": count("in_progress"),
                "completed": count("completed"),
            },
            "revenue_month": sum(invoiced.mapped("amount_total")),
            "trips_today": [short(t) for t in trips_today[:8]],
            "quotes_followup": [short(t) for t in quotes[:5]],
            "maintenance_due": [{
                "id": v.id,
                "plate": v.plate or "",
                "vehicle": "%s %s" % (v.make or "", v.model or ""),
                "status": v.status,
            } for v in maintenance[:8]],
            "licence_due": [{
                "id": d.id,
                "name": d.name or "",
                "due": d.licence_expiry.isoformat() if d.licence_expiry else "",
            } for d in licence_due[:8]],
            "activity": activity,
            "currency": company.currency_id.name or "",
        }

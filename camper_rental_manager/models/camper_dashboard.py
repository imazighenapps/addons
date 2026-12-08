# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class CamperRentalDashboard(models.Model):
    _inherit = "camper.rental"

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        now = fields.Datetime.now()
        company = self.env.company
        vehicles = self.env["camper.vehicle"]
        fleet = vehicles.search([("company_id", "=", company.id)])
        available = fleet.filtered(lambda v: v.status == "available")
        rented = fleet.filtered(lambda v: v.status == "rented")
        cleaning = fleet.filtered(lambda v: v.status == "cleaning")

        def count(state):
            return self.search_count([
                ("company_id", "=", company.id),
                ("state", "=", state),
            ])

        def short(rental):
            return {
                "id": rental.id,
                "name": rental.name,
                "plate": rental.vehicle_id.plate or "",
                "vehicle": "%s %s" % (rental.vehicle_id.make or "",
                                      rental.vehicle_id.model or ""),
                "customer": rental.customer_id.name or "",
                "total": rental.amount_total,
            }

        pickups_today = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "confirmed"),
            ("date_pickup", ">=", fields.Datetime.to_string(today)),
            ("date_pickup", "<",
             fields.Datetime.to_string(today + timedelta(days=1))),
        ], order="date_pickup")
        returns_today = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "handed_over"),
            ("date_return", ">=", fields.Datetime.to_string(today)),
            ("date_return", "<",
             fields.Datetime.to_string(today + timedelta(days=1))),
        ], order="date_return")
        overdue = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "handed_over"),
            ("date_return", "<", now),
        ], order="date_return")
        maintenance_due = fleet.filtered(lambda v: (
            (v.next_maintenance_date
             and v.next_maintenance_date <= today + timedelta(days=30))
            or (v.next_maintenance_km and v.mileage
                and v.mileage >= v.next_maintenance_km)
            or (v.technical_expiry
                and v.technical_expiry <= today + timedelta(days=30))
            or (v.insurance_expiry
                and v.insurance_expiry <= today + timedelta(days=30))
        ))

        invoiced = self.env["account.move"].search([
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("invoice_date", ">=", month_start),
            ("invoice_origin", "like", "RENT/%"),
        ])

        activity = []
        for offset in range(13, -1, -1):
            day = today - timedelta(days=offset)
            pickups = self.search_count([
                ("company_id", "=", company.id),
                ("date_pickup", ">=", fields.Datetime.to_string(day)),
                ("date_pickup", "<",
                 fields.Datetime.to_string(day + timedelta(days=1))),
                ("state", "!=", "cancelled"),
            ])
            activity.append({"label": day.strftime("%d/%m"), "count": pickups})

        utilization = (100.0 * len(rented) / len(fleet)) if fleet else 0.0

        return {
            "company": company.name or "",
            "date": today.isoformat(),
            "fleet_total": len(fleet),
            "available": len(available),
            "rented": len(rented),
            "cleaning": len(cleaning),
            "utilization": utilization,
            "counts": {
                "draft": count("draft"),
                "confirmed": count("confirmed"),
                "handed_over": count("handed_over"),
                "returned": count("returned"),
                "invoiced": count("invoiced"),
            },
            "revenue_month": sum(invoiced.mapped("amount_total")),
            "pickups_today": [short(r) for r in pickups_today[:8]],
            "returns_today": [short(r) for r in returns_today[:8]],
            "overdue": [{
                **short(r),
                "days_late": max(0, (now - r.date_return).days)
                if r.date_return else 0,
            } for r in overdue[:8]],
            "maintenance_due": [
                {
                    "id": v.id,
                    "plate": v.plate or "",
                    "vehicle": "%s %s" % (v.make or "", v.model or ""),
                    "status": v.status,
                } for v in maintenance_due[:8]
            ],
            "activity": activity,
            "currency": company.currency_id.name or "",
        }

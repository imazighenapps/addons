# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class PoolProjectDashboard(models.Model):
    _inherit = "pool.project"

    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        company = self.env.company

        def count(state):
            return self.search_count([
                ("company_id", "=", company.id),
                ("state", "=", state)])

        def short(project):
            return {
                "id": project.id,
                "name": project.name,
                "title": project.project_title or project.name,
                "customer": project.customer_id.name or "",
                "progress": round(project.stages_progress or 0.0),
                "total": project.amount_total,
            }

        in_progress = self.search([
            ("company_id", "=", company.id),
            ("state", "=", "in_progress"),
        ], order="date_start")
        milestones_due = self.env["pool.milestone"].search([
            ("paid", "=", False),
            ("due_date", "!=", False),
            ("due_date", "<=", today + timedelta(days=14)),
            ("project_id.company_id", "=", company.id),
            ("project_id.state", "in", ["confirmed", "in_progress",
                                        "commissioned", "handed_over"]),
        ], order="due_date")
        invoiced = self.env["account.move"].search([
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("invoice_date", ">=", month_start),
            ("invoice_origin", "like", "POOL/%"),
        ])
        warranty_due = self.search([
            ("company_id", "=", company.id),
            ("state", "in", ["handed_over", "invoiced"]),
            ("warranty_expiry", "!=", False),
            ("warranty_expiry", ">=", today),
            ("warranty_expiry", "<=", today + timedelta(days=90)),
        ], order="warranty_expiry")

        activity = []
        for offset in range(13, -1, -1):
            day = today - timedelta(days=offset)
            activity.append({
                "label": day.strftime("%d/%m"),
                "count": self.search_count([
                    ("company_id", "=", company.id),
                    ("date_start", "=", day),
                    ("state", "!=", "cancelled"),
                ]),
            })

        pools_built = self.env["pool.pool"].search_count([
            ("company_id", "=", company.id)])

        return {
            "company": company.name or "",
            "date": today.isoformat(),
            "pools_built": pools_built,
            "counts": {
                "draft": count("draft"),
                "confirmed": count("confirmed"),
                "in_progress": count("in_progress"),
                "handed_over": count("handed_over") + count("invoiced"),
            },
            "revenue_month": sum(invoiced.mapped("amount_total")),
            "in_progress": [short(p) for p in in_progress[:8]],
            "milestones_due": [{
                "id": m.id,
                "label": m.label,
                "amount": m.amount,
                "due": m.due_date.isoformat() if m.due_date else "",
                "project": m.project_id.name,
                "customer": m.project_id.customer_id.name or "",
            } for m in milestones_due[:8]],
            "milestones_due_total": sum(milestones_due.mapped("amount")),
            "warranty_due": [{
                "id": p.id,
                "title": p.project_title or p.name,
                "customer": p.customer_id.name or "",
                "due": p.warranty_expiry.isoformat() if p.warranty_expiry else "",
            } for p in warranty_due[:8]],
            "activity": activity,
            "currency": company.currency_id.name or "",
        }

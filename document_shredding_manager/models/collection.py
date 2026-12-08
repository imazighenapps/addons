# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ShredCollection(models.Model):
    _name = "shred.collection"
    _description = "Document Collection"
    _order = "scheduled_date desc, id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Collection Ref", default=lambda self: _("New"),
        copy=False, readonly=True, index=True)
    route_id = fields.Many2one(
        "shred.route", string="Route", ondelete="set null",
        check_company=True)
    service_point_id = fields.Many2one(
        "shred.service.point", string="Service Point", required=True,
        ondelete="restrict", check_company=True, tracking=True)
    contract_id = fields.Many2one(
        "shred.contract", string="Contract", ondelete="set null",
        check_company=True)
    scheduled_date = fields.Date(
        string="Scheduled Date", required=True,
        default=lambda self: fields.Date.context_today(self), tracking=True)
    status = fields.Selection(
        [("planned", "Planned"), ("collected", "Collected"),
         ("received", "Received"), ("destroyed", "Destroyed"),
         ("cancelled", "Cancelled")],
        string="Status", default="planned", required=True,
        copy=False, tracking=True, index=True)
    line_ids = fields.One2many(
        "shred.collection.line", "collection_id", string="Container Lines")
    exception_notes = fields.Text(string="Exception Notes")
    exception_resolved = fields.Boolean(
        string="Exception Resolved", default=False)
    seal_mismatch = fields.Boolean(
        string="Seal Mismatch", compute="_compute_seal_mismatch",
        store=True, index=True,
        help="True when a line has both a seal-out and a different "
             "seal-in number.")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        index=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("shred.collection")
                    or _("New"))
        return super().create(vals_list)

    @api.depends("line_ids", "line_ids.seal_out", "line_ids.seal_in")
    def _compute_seal_mismatch(self):
        for collection in self:
            collection.seal_mismatch = any(
                line.seal_out and line.seal_in
                and line.seal_out != line.seal_in
                for line in collection.line_ids)

    @api.constrains("line_ids.container_id", "service_point_id")
    def _check_container_service_point(self):
        # A container assigned to another site cannot be collected here.
        # Containers not assigned to any site yet are allowed.
        for collection in self:
            for line in collection.line_ids:
                assigned = line.container_id.service_point_id
                if assigned and assigned != collection.service_point_id:
                    raise ValidationError(_(
                        "Container %s is assigned to site %s and cannot "
                        "be collected at site %s.") % (
                            line.container_id.code, assigned.name,
                            collection.service_point_id.name))

    def _check_seals_for_collect(self):
        for collection in self:
            if not collection.service_point_id.seal_required:
                continue
            for line in collection.line_ids:
                if not line.seal_out:
                    raise ValidationError(_(
                        "Seal number is required on every container line "
                        "for site %s (container %s).") % (
                            collection.service_point_id.name,
                            line.container_id.code))

    def action_collect(self):
        """Mark planned collections as collected.

        Validates the container/site assignment and the seals required
        by the service point, then puts every container of the lines
        in transit with its seal-out number as current seal.
        """
        for collection in self:
            if collection.status != "planned":
                raise UserError(_(
                    "Only a planned collection can be collected."))
        self._check_container_service_point()
        self._check_seals_for_collect()
        containers_by_seal = {}
        for collection in self:
            for line in collection.line_ids:
                seal_no = line.seal_out or line.container_id.current_seal_no
                containers_by_seal.setdefault(seal_no, line.container_id[:0])
                containers_by_seal[seal_no] |= line.container_id
        for seal_no, containers in containers_by_seal.items():
            containers.write({
                "status": "in_transit",
                "current_seal_no": seal_no,
            })
        self.write({"status": "collected"})
        return True

    def action_receive(self):
        """Mark collected collections as received at the depot."""
        for collection in self:
            if collection.status != "collected":
                raise UserError(_(
                    "Only a collected collection can be received."))
        self.mapped("line_ids.container_id").write({"status": "at_depot"})
        self.write({"status": "received"})
        return True

    # ------------------------------------------------------------------
    # Daily generation of due collections
    # ------------------------------------------------------------------
    @api.model
    def cron_generate_collections(self):
        """Create today's collections for due service points.

        A site is due when it has an active contract covering today
        for its client in its company and:
        - weekly: site weekday == today's weekday;
        - biweekly: (today - contract start) in days is a multiple
          of 14;
        - monthly: today's day == site day of month.

        Idempotent per (service point, scheduled date): an existing
        non-cancelled collection for today skips the site. All due
        collections of a company share the route of the day (created
        when missing).
        """
        today = fields.Date.context_today(self)
        sites = self.env["shred.service.point"].search(
            [("active", "=", True)])
        if not sites:
            return True

        contracts = self.env["shred.contract"].search([
            ("state", "=", "active"),
            ("date_start", "<=", today),
            ("date_end", ">=", today),
            ("partner_id", "in", sites.mapped("partner_id").ids),
        ], order="date_start desc, id desc")
        contract_by_key = {}
        for contract in contracts:
            key = (contract.partner_id.id, contract.company_id.id)
            contract_by_key.setdefault(key, contract)

        existing = self.search([
            ("scheduled_date", "=", today),
            ("status", "!=", "cancelled"),
            ("service_point_id", "in", sites.ids),
        ])
        existing_site_ids = set(existing.mapped("service_point_id").ids)

        route_by_company = {}
        for site in sites:
            contract = contract_by_key.get(
                (site.partner_id.id, site.company_id.id))
            if not contract or site.id in existing_site_ids:
                continue
            if site.frequency == "weekly":
                due = site.weekday == today.weekday()
            elif site.frequency == "biweekly":
                due = (today - contract.date_start).days % 14 == 0
            else:  # monthly
                due = today.day == site.day_of_month
            if not due:
                continue
            route = route_by_company.get(site.company_id.id)
            if route is None:
                route = self.env["shred.route"].search([
                    ("date", "=", today),
                    ("company_id", "=", site.company_id.id),
                ], order="id", limit=1)
                if not route:
                    route = self.env["shred.route"].create({
                        "date": today,
                        "company_id": site.company_id.id,
                    })
                route_by_company[site.company_id.id] = route
            self.create({
                "service_point_id": site.id,
                "contract_id": contract.id,
                "route_id": route.id,
                "scheduled_date": today,
                "company_id": site.company_id.id,
            })
        return True

    # ------------------------------------------------------------------
    # Dashboard data (OWL frontend)
    # ------------------------------------------------------------------
    @api.model
    def get_dashboard_data(self):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        company = self.env.company
        routes = self.env["shred.route"]
        containers = self.env["shred.container"]
        batches = self.env["shred.destruction.batch"]
        certificates = self.env["shred.certificate"]

        today_collections = self.search([
            ("company_id", "=", company.id),
            ("scheduled_date", "=", today),
        ], order="scheduled_date, id")
        seal_alerts = self.search([
            ("company_id", "=", company.id),
            ("seal_mismatch", "=", True),
            ("exception_resolved", "=", False),
        ], order="scheduled_date, id")
        pending_batches = batches.search([
            ("company_id", "=", company.id),
            ("state", "=", "draft"),
        ], order="date, id")
        invoiced = self.env["account.move"].search([
            ("move_type", "=", "out_invoice"),
            ("state", "=", "posted"),
            ("company_id", "=", company.id),
            ("invoice_date", ">=", month_start),
            ("invoice_origin", "like", "SHRED/%"),
        ])

        activity = []
        for offset in range(13, -1, -1):
            day = today - timedelta(days=offset)
            activity.append({
                "label": day.strftime("%d/%m"),
                "count": self.search_count([
                    ("company_id", "=", company.id),
                    ("scheduled_date", "=", day),
                    ("status", "!=", "cancelled"),
                ]),
            })

        today_list = [{
            "id": collection.id,
            "name": collection.name or "",
            "site": collection.service_point_id.name or "",
            "partner": collection.service_point_id.partner_id.name or "",
            "status": collection.status or "",
        } for collection in today_collections[:8]]
        seal_list = [{
            "id": collection.id,
            "collection": collection.name or "",
            "site": collection.service_point_id.name or "",
        } for collection in seal_alerts[:8]]
        batch_list = [{
            "id": batch.id,
            "name": batch.name or "",
            "date": batch.date.isoformat() if batch.date else "",
        } for batch in pending_batches[:8]]

        return {
            "company": company.name or "",
            "date": today.isoformat(),
            "counts": {
                "routes_today": routes.search_count([
                    ("company_id", "=", company.id),
                    ("date", "=", today),
                ]),
                "collections_today": len(today_collections),
                "overdue": self.search_count([
                    ("company_id", "=", company.id),
                    ("scheduled_date", "<", today),
                    ("status", "in", ("planned", "collected")),
                ]),
                "containers_at_customers": containers.search_count([
                    ("company_id", "=", company.id),
                    ("status", "=", "at_customer"),
                ]),
                "seal_mismatches": len(seal_alerts),
                "batches_pending": len(pending_batches),
                "certificates_month": certificates.search_count([
                    ("company_id", "=", company.id),
                    ("state", "=", "issued"),
                    ("date", ">=", month_start),
                ]),
            },
            "revenue_month": sum(invoiced.mapped("amount_total")),
            # Nested (brief) and flat (OWL dashboard) spellings of the
            # same lists, so both consumers read the same payload.
            "lists": {
                "today_collections": today_list,
                "seal_alerts": seal_list,
                "pending_batches": batch_list,
            },
            "today_collections": today_list,
            "seal_alerts": seal_list,
            "pending_batches": batch_list,
            "activity": activity,
            "currency": company.currency_id.name or "",
        }


class ShredCollectionLine(models.Model):
    _name = "shred.collection.line"
    _description = "Collection Container Line"
    _order = "id"

    collection_id = fields.Many2one(
        "shred.collection", string="Collection", required=True,
        ondelete="cascade", check_company=True)
    container_id = fields.Many2one(
        "shred.container", string="Container", required=True,
        ondelete="restrict", check_company=True)
    service_point_id = fields.Many2one(
        related="collection_id.service_point_id", store=True,
        readonly=True, string="Service Point")
    action_type = fields.Selection(
        [("exchanged", "Exchanged"), ("collected", "Collected"),
         ("left", "Left")],
        string="Action", default="exchanged", required=True)
    seal_out = fields.Char(string="Seal Out")
    seal_in = fields.Char(string="Seal In")
    bags_count = fields.Integer(string="Bags", default=1)
    weight_kg = fields.Float(string="Weight (kg)")

    @api.constrains("container_id", "collection_id")
    def _check_container_service_point(self):
        # Same rule as on the collection, triggered when a line is
        # created or rewritten directly.
        for line in self:
            assigned = line.container_id.service_point_id
            if assigned and assigned != line.collection_id.service_point_id:
                raise ValidationError(_(
                    "Container %s is assigned to site %s and cannot "
                    "be collected at site %s.") % (
                        line.container_id.code, assigned.name,
                        line.collection_id.service_point_id.name))

    @api.constrains("bags_count", "weight_kg")
    def _check_line_values(self):
        for line in self:
            if line.bags_count and line.bags_count < 0:
                raise ValidationError(_(
                    "The bag count cannot be negative."))
            if line.weight_kg and line.weight_kg < 0:
                raise ValidationError(_(
                    "The weight cannot be negative."))

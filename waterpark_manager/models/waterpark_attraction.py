# -*- coding: utf-8 -*-
import datetime

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class WaterparkAttraction(models.Model):
    _name = "waterpark.attraction"
    _description = "Waterpark Attraction / Basin"
    _order = "zone, code, id"
    _check_company_auto = True

    name = fields.Char(string="Name", required=True)
    code = fields.Char(string="Code", required=True, index=True)
    attraction_type = fields.Selection(
        string="Type",
        selection=[
            ("slide", "Slide"),
            ("pool", "Pool"),
            ("children_pool", "Children Pool"),
            ("other", "Other"),
        ],
        required=True,
    )
    zone = fields.Char(string="Zone", required=True)
    operational_status = fields.Selection(
        string="Operational Status",
        selection=[
            ("in_service", "In Service"),
            ("maintenance", "Maintenance"),
            ("out_of_service", "Out of Service"),
        ],
        required=True,
        default="in_service",
    )
    is_active = fields.Boolean(
        string="Active", required=True, default=True
    )
    expected_open_time = fields.Float(
        string="Expected Opening Time",
        required=True,
        default=9.0,
    )
    responsible_id = fields.Many2one(
        comodel_name="res.users",
        string="Zone Responsible",
        ondelete="set null",
    )
    description = fields.Text(string="Description")

    execution_ids = fields.One2many(
        comodel_name="waterpark.checklist.execution",
        inverse_name="attraction_id",
        string="Checklist Executions",
    )
    water_test_ids = fields.One2many(
        comodel_name="waterpark.water.test",
        inverse_name="attraction_id",
        string="Water Tests",
    )
    incident_ids = fields.One2many(
        comodel_name="waterpark.incident",
        inverse_name="attraction_id",
        string="Incidents",
    )
    maintenance_ids = fields.One2many(
        comodel_name="waterpark.maintenance.order",
        inverse_name="attraction_id",
        string="Maintenance Orders",
    )
    planning_assignment_ids = fields.One2many(
        comodel_name="waterpark.planning.assignment",
        inverse_name="attraction_id",
        string="Planning Assignments",
    )

    execution_count = fields.Integer(
        string="Executions Count",
        compute="_compute_counts",
    )
    water_test_count = fields.Integer(
        string="Water Tests Count",
        compute="_compute_counts",
    )
    open_incident_count = fields.Integer(
        string="Open Incidents Count",
        compute="_compute_counts",
    )
    open_maintenance_count = fields.Integer(
        string="Open Maintenance Count",
        compute="_compute_counts",
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    _waterpark_attraction_code_company_uniq = models.Constraint(
        'UNIQUE(code, company_id)',
        'An attraction with this code already exists in this company.',
    )
    _waterpark_attraction_expected_open_time_check = models.Constraint(
        'CHECK(expected_open_time >= 0 AND expected_open_time < 24)',
        'Expected opening time must be between 0 and 24.',
    )

    @api.depends("execution_ids")
    def _compute_counts(self):
        for record in self:
            record.execution_count = len(record.execution_ids)
            record.water_test_count = len(record.water_test_ids)
            record.open_incident_count = len(
                [inc for inc in record.incident_ids if inc.state != "closed"]
            )
            record.open_maintenance_count = len(
                [
                    order
                    for order in record.maintenance_ids
                    if order.state in ("requested", "planned")
                ]
            )

    # -- Pre-create / write guards (spec 5.1) ------------------------------

    def _check_code_unique_vals(self, vals_list, exclude_ids=()):
        seen = set()
        for vals in vals_list:
            code = vals.get("code")
            if not code:
                continue
            company_id = vals.get("company_id") or self.env.company.id
            key = (code, company_id)
            if key in seen:
                raise ValidationError(
                    _("An attraction with code '%s' already exists in this company.")
                    % code
                )
            seen.add(key)
        codes = [vals.get("code") for vals in vals_list if vals.get("code")]
        company_ids = [
            vals.get("company_id") or self.env.company.id for vals in vals_list
        ]
        if codes:
            domain = [("code", "in", codes), ("company_id", "in", company_ids)]
            if exclude_ids:
                domain.append(("id", "not in", list(exclude_ids)))
            existing = self.search(domain)
            for record in existing:
                if (record.code, record.company_id.id) in seen:
                    raise ValidationError(
                        _(
                            "An attraction with code '%s' already exists in this company."
                        )
                        % record.code
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].strip().upper()
        self._check_code_unique_vals(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of an attraction cannot be changed.")
                    )
        if vals.get("code"):
            vals = dict(vals)
            vals["code"] = vals["code"].strip().upper()
            vals_list = []
            for record in self:
                merged = {"code": vals["code"], "company_id": record.company_id.id}
                vals_list.append(merged)
            # Batch of one code against many records: check each record
            # against the others via a single-record guard per record.
            for record, merged in zip(self, vals_list):
                self._check_code_unique_vals([merged], exclude_ids=record.ids)
        return super().write(vals)

    # -- Smart buttons ------------------------------------------------------

    def _open_related_action(self, model_name, action_name):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": action_name,
            "res_model": model_name,
            "view_mode": "list,form",
            "domain": [("attraction_id", "=", self.id)],
            "context": {"default_attraction_id": self.id},
        }

    def action_open_checklist_executions(self):
        return self._open_related_action(
            "waterpark.checklist.execution", _("Checklist Executions")
        )

    def action_open_water_tests(self):
        return self._open_related_action(
            "waterpark.water.test", _("Water Tests")
        )

    def action_open_incidents(self):
        return self._open_related_action("waterpark.incident", _("Incidents"))

    def action_open_maintenance_orders(self):
        return self._open_related_action(
            "waterpark.maintenance.order", _("Maintenance Orders")
        )

    # -- Dashboard (spec 7.8) ----------------------------------------------

    @api.model
    def get_dashboard_data(self):
        company = self.env.company
        today = fields.Date.context_today(self)
        week_start = today - datetime.timedelta(days=6)

        attractions = self.search(
            [("company_id", "=", company.id), ("is_active", "=", True)]
        )
        attractions_total = len(attractions)

        executions_today = self.env["waterpark.checklist.execution"].search(
            [("execution_date", "=", today), ("company_id", "=", company.id)]
        )
        water_tests_today = self.env["waterpark.water.test"].search(
            [("test_date", "=", today), ("company_id", "=", company.id)]
        )

        closure_model = self.env["waterpark.daily.closure"]
        pending_groups = closure_model._get_pending_water_retests(today)
        pending_details = []
        for group in pending_groups:
            attraction = self.browse(group["attraction_id"])
            parameter = self.env["waterpark.water.parameter"].browse(
                group["parameter_id"]
            )
            pending_details.append(
                {
                    "attraction_name": attraction.name or "",
                    "parameter_name": parameter.name or "",
                    "test_id": group["test_id"],
                }
            )
        pending_details.sort(
            key=lambda item: (item["attraction_name"], item["parameter_name"])
        )

        incidents_today_records = self.env["waterpark.incident"].search(
            [("incident_date", "=", today), ("company_id", "=", company.id)]
        )
        incidents_open_records = self.env["waterpark.incident"].search(
            [
                ("company_id", "=", company.id),
                ("state", "!=", "closed"),
                ("incident_date", "<=", today),
            ]
        )
        incidents_critical_open = self.env["waterpark.incident"].search(
            [
                ("company_id", "=", company.id),
                ("state", "!=", "closed"),
                ("incident_date", "<=", today),
                ("severity", "in", ("high", "critical")),
            ]
        )

        maintenances_due = self.env["waterpark.maintenance.order"].search_count(
            [
                ("company_id", "=", company.id),
                ("state", "in", ("requested", "planned")),
                "|",
                ("planned_date", "=", False),
                ("planned_date", "<=", today),
            ]
        )
        maintenances_overdue = self.env[
            "waterpark.maintenance.order"
        ].search_count(
            [
                ("company_id", "=", company.id),
                ("state", "in", ("requested", "planned")),
                ("planned_date", "!=", False),
                ("planned_date", "<", today),
            ]
        )

        closure_reason_counts = {
            "weather": 0,
            "maintenance": 0,
            "incident": 0,
            "staffing": 0,
            "water_quality": 0,
            "other": 0,
        }
        for execution in executions_today:
            if execution.state == "closed" and execution.closure_reason_code:
                if execution.closure_reason_code in closure_reason_counts:
                    closure_reason_counts[execution.closure_reason_code] += 1

        executions_week = self.env["waterpark.checklist.execution"].search(
            [
                ("execution_date", ">=", week_start),
                ("execution_date", "<=", today),
                ("company_id", "=", company.id),
            ]
        )
        water_tests_week_out = self.env["waterpark.water.test"].search_count(
            [
                ("test_date", ">=", week_start),
                ("test_date", "<=", today),
                ("company_id", "=", company.id),
                ("is_out_of_range", "=", True),
            ]
        )
        week_retests_pending = 0
        for offset in range(7):
            day = week_start + datetime.timedelta(days=offset)
            week_retests_pending += len(
                closure_model._get_pending_water_retests(day)
            )

        incidents_week = self.env["waterpark.incident"].search(
            [
                ("incident_date", ">=", week_start),
                ("incident_date", "<=", today),
                ("company_id", "=", company.id),
            ]
        )

        basins = self.search(
            [
                ("company_id", "=", company.id),
                ("is_active", "=", True),
                ("attraction_type", "in", ("pool", "children_pool")),
            ]
        )
        tested_basin_ids = set()
        water_tests_week = self.env["waterpark.water.test"].search(
            [
                ("test_date", ">=", week_start),
                ("test_date", "<=", today),
                ("company_id", "=", company.id),
            ]
        )
        for test in water_tests_week:
            tested_basin_ids.add(test.attraction_id.id)
        basins_without_test = sorted(
            basin.name for basin in basins if basin.id not in tested_basin_ids
        )

        blocked_week = [ex for ex in executions_week if ex.state == "blocked"]
        blocked_names = sorted(
            {ex.attraction_id.name for ex in blocked_week if ex.attraction_id.name}
        )[:50]

        return {
            "date": today.isoformat(),
            "company_id": company.id,
            "attractions_total": attractions_total,
            "attractions_open_today": len(
                [ex for ex in executions_today if ex.state == "done"]
            ),
            "attractions_closed_today": len(
                [ex for ex in executions_today if ex.state == "closed"]
            ),
            "attractions_blocked_today": len(
                [ex for ex in executions_today if ex.state == "blocked"]
            ),
            "attractions_without_checklist_today": attractions_total
            - len(executions_today),
            "checklists_total_today": len(executions_today),
            "checklists_completed_today": len(
                [ex for ex in executions_today if ex.state != "draft"]
            ),
            "checklists_incomplete_today": len(
                [ex for ex in executions_today if ex.state == "draft"]
            ),
            "checklists_conforming_today": len(
                [ex for ex in executions_today if ex.state == "done"]
            ),
            "water_tests_today": len(water_tests_today),
            "water_tests_out_of_range_today": len(
                [test for test in water_tests_today if test.is_out_of_range]
            ),
            "water_retests_pending": len(pending_groups),
            "water_retests_pending_details": pending_details,
            "incidents_open": len(incidents_open_records),
            "incidents_critical_open": len(incidents_critical_open),
            "incidents_today": len(incidents_today_records),
            "maintenances_due": maintenances_due,
            "maintenances_overdue": maintenances_overdue,
            "closure_reason_counts": closure_reason_counts,
            "week": {
                "checklists_blocked": len(blocked_week),
                "checklists_incomplete": len(
                    [ex for ex in executions_week if ex.state == "draft"]
                ),
                "water_tests_out_of_range": water_tests_week_out,
                "water_retests_pending": week_retests_pending,
                "incidents_opened": len(incidents_week),
                "incidents_critical_opened": len(
                    [
                        inc
                        for inc in incidents_week
                        if inc.severity in ("high", "critical")
                    ]
                ),
                "basins_without_water_test_7d": basins_without_test,
            },
            "recent_blocked_attraction_names": blocked_names,
        }

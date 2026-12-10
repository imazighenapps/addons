# -*- coding: utf-8 -*-
import datetime

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .waterpark_checklist_execution import is_waterpark_manager

class WaterparkDailyClosure(models.Model):
    _name = "waterpark.daily.closure"
    _description = "Waterpark Daily Closure"
    _order = "closure_date desc, id desc"
    _check_company_auto = True

    name = fields.Char(string="Name", compute="_compute_name", store=True)
    closure_date = fields.Date(
        string="Closure Date",
        required=True,
        default=lambda self: fields.Date.context_today(self),
        index=True,
    )
    state = fields.Selection(
        string="State",
        selection=[
            ("draft", "Draft"),
            ("validated", "Validated"),
        ],
        required=True,
        default="draft",
        index=True,
    )
    responsible_id = fields.Many2one(
        comodel_name="res.users",
        string="Closure Responsible",
        required=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    validated_by = fields.Many2one(
        comodel_name="res.users",
        string="Validated By",
        ondelete="set null",
        readonly=True,
    )
    validated_at = fields.Datetime(string="Validated At", readonly=True)
    notes = fields.Text(string="Notes")

    execution_ids = fields.One2many(
        comodel_name="waterpark.checklist.execution",
        inverse_name="company_id",
        string="Executions of the Day",
        compute="_compute_day_records",
    )
    water_test_ids = fields.One2many(
        comodel_name="waterpark.water.test",
        inverse_name="company_id",
        string="Water Tests of the Day",
        compute="_compute_day_records",
    )
    incident_ids = fields.One2many(
        comodel_name="waterpark.incident",
        inverse_name="company_id",
        string="Incidents of the Day",
        compute="_compute_day_records",
    )

    closure_reason_summary = fields.Char(
        string="Closure Reason Summary", compute="_compute_counters"
    )
    attractions_total_count = fields.Integer(
        string="Attractions Total", compute="_compute_counters"
    )
    attractions_open_count = fields.Integer(
        string="Attractions Open", compute="_compute_counters"
    )
    attractions_closed_count = fields.Integer(
        string="Attractions Closed", compute="_compute_counters"
    )
    attractions_blocked_count = fields.Integer(
        string="Attractions Blocked", compute="_compute_counters"
    )
    checklists_total_count = fields.Integer(
        string="Checklists Total", compute="_compute_counters"
    )
    checklists_incomplete_count = fields.Integer(
        string="Checklists Incomplete", compute="_compute_counters"
    )
    checklists_completed_count = fields.Integer(
        string="Checklists Completed", compute="_compute_counters"
    )
    checklists_blocked_count = fields.Integer(
        string="Checklists Blocked", compute="_compute_counters"
    )
    water_tests_today_count = fields.Integer(
        string="Water Tests Today", compute="_compute_counters"
    )
    water_tests_out_of_range_count = fields.Integer(
        string="Water Tests Out of Range", compute="_compute_counters"
    )
    water_retests_pending_count = fields.Integer(
        string="Water Retests Pending", compute="_compute_counters"
    )
    incidents_today_count = fields.Integer(
        string="Incidents Today", compute="_compute_counters"
    )
    incidents_open_today_count = fields.Integer(
        string="Incidents Open Today", compute="_compute_counters"
    )
    incidents_critical_open_today_count = fields.Integer(
        string="Critical Open Incidents Today", compute="_compute_counters"
    )
    maintenances_due_count = fields.Integer(
        string="Maintenances Due", compute="_compute_counters"
    )

    snapshot_attractions_open_count = fields.Integer(
        string="Snapshot Attractions Open", default=0
    )
    snapshot_attractions_closed_count = fields.Integer(
        string="Snapshot Attractions Closed", default=0
    )
    snapshot_checklists_incomplete_count = fields.Integer(
        string="Snapshot Checklists Incomplete", default=0
    )
    snapshot_checklists_blocked_count = fields.Integer(
        string="Snapshot Checklists Blocked", default=0
    )
    snapshot_water_tests_out_of_range_count = fields.Integer(
        string="Snapshot Water Tests Out of Range", default=0
    )
    snapshot_water_retests_pending_count = fields.Integer(
        string="Snapshot Water Retests Pending", default=0
    )
    snapshot_incidents_open_count = fields.Integer(
        string="Snapshot Incidents Open", default=0
    )
    snapshot_maintenances_due_count = fields.Integer(
        string="Snapshot Maintenances Due", default=0
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    _waterpark_daily_closure_date_company_uniq = models.Constraint(
        'UNIQUE(closure_date, company_id)',
        'A daily closure already exists for this date and company.',
    )

    @api.depends("closure_date", "company_id")
    def _compute_name(self):
        for record in self:
            record.name = "%s — %s" % (
                record.closure_date or "",
                record.company_id.name or "",
            )

    def _day_executions(self):
        return self.env["waterpark.checklist.execution"].search(
            [
                ("execution_date", "=", self.closure_date),
                ("company_id", "=", self.company_id.id),
            ]
        )

    def _day_water_tests(self):
        return self.env["waterpark.water.test"].search(
            [
                ("test_date", "=", self.closure_date),
                ("company_id", "=", self.company_id.id),
            ]
        )

    def _day_incidents(self):
        return self.env["waterpark.incident"].search(
            [
                ("incident_date", "=", self.closure_date),
                ("company_id", "=", self.company_id.id),
            ]
        )

    @api.depends("closure_date", "company_id")
    def _compute_day_records(self):
        for record in self:
            record.execution_ids = record._day_executions()
            record.water_test_ids = record._day_water_tests()
            record.incident_ids = record._day_incidents()

    @api.depends("closure_date", "company_id")
    def _compute_counters(self):
        labels = {
            "weather": _("Weather"),
            "maintenance": _("Maintenance"),
            "incident": _("Incident"),
            "staffing": _("Staffing"),
            "water_quality": _("Water Quality"),
            "other": _("Other"),
        }
        order = [
            "weather",
            "maintenance",
            "incident",
            "staffing",
            "water_quality",
            "other",
        ]
        for record in self:
            executions = record._day_executions()
            water_tests = record._day_water_tests()
            incidents = record._day_incidents()
            record.attractions_total_count = self.env[
                "waterpark.attraction"
            ].search_count(
                [
                    ("company_id", "=", record.company_id.id),
                    ("is_active", "=", True),
                ]
            )
            record.attractions_open_count = len(
                [ex for ex in executions if ex.state == "done"]
            )
            record.attractions_closed_count = len(
                [ex for ex in executions if ex.state == "closed"]
            )
            record.attractions_blocked_count = len(
                [ex for ex in executions if ex.state == "blocked"]
            )
            record.checklists_total_count = len(executions)
            record.checklists_incomplete_count = len(
                [ex for ex in executions if ex.state == "draft"]
            )
            record.checklists_completed_count = len(
                [ex for ex in executions if ex.state != "draft"]
            )
            record.checklists_blocked_count = record.attractions_blocked_count
            record.water_tests_today_count = len(water_tests)
            record.water_tests_out_of_range_count = len(
                [test for test in water_tests if test.is_out_of_range]
            )
            record.water_retests_pending_count = len(
                self._compute_pending_retests(
                    record.closure_date, record.company_id
                )
            )
            record.incidents_today_count = len(incidents)
            record.incidents_open_today_count = len(
                [inc for inc in incidents if inc.state != "closed"]
            )
            record.incidents_critical_open_today_count = len(
                [
                    inc
                    for inc in incidents
                    if inc.state != "closed"
                    and inc.severity in ("high", "critical")
                ]
            )
            record.maintenances_due_count = self.env[
                "waterpark.maintenance.order"
            ].search_count(
                [
                    ("company_id", "=", record.company_id.id),
                    ("state", "in", ("requested", "planned")),
                    "|",
                    ("planned_date", "=", False),
                    ("planned_date", "<=", record.closure_date),
                ]
            )
            counts = {code: 0 for code in order}
            for execution in executions:
                if (
                    execution.state == "closed"
                    and execution.closure_reason_code in counts
                ):
                    counts[execution.closure_reason_code] += 1
            parts = [
                "%s : %s" % (labels[code], counts[code])
                for code in order
                if counts[code] > 0
            ]
            record.closure_reason_summary = ", ".join(parts)

    # -- Pending water retests helper (spec 7.5) ---------------------------

    @api.model
    def _compute_pending_retests(self, date_value, company):
        if isinstance(date_value, str):
            date_value = fields.Date.from_string(date_value)
        company_id = company.id if hasattr(company, "id") else company
        line_model = self.env["waterpark.water.test.line"]
        candidates = line_model.search(
            [
                ("test_id.test_date", "=", date_value),
                ("company_id", "=", company_id),
                ("result", "=", "out_of_range"),
            ]
        )
        candidates = sorted(
            candidates,
            key=lambda line: (
                line.test_id.tested_at or datetime.datetime.min,
                line.id,
            ),
        )
        groups = {}
        for line in candidates:
            test = line.test_id
            resolved = line_model.search_count(
                [
                    ("test_id.attraction_id", "=", test.attraction_id.id),
                    ("test_id.test_date", "=", date_value),
                    ("test_id.tested_at", ">", test.tested_at),
                    ("parameter_id", "=", line.parameter_id.id),
                    ("result", "=", "conforming"),
                    ("company_id", "=", company_id),
                ]
            )
            if resolved:
                continue
            key = (test.attraction_id.id, line.parameter_id.id)
            current = groups.get(key)
            candidate_key = (
                test.tested_at or datetime.datetime.min,
                line.id,
            )
            if current is None or candidate_key > current[0]:
                groups[key] = (
                    candidate_key,
                    {
                        "attraction_id": test.attraction_id.id,
                        "parameter_id": line.parameter_id.id,
                        "test_id": test.id,
                        "line_id": line.id,
                    },
                )
        result = [value[1] for value in groups.values()]
        result.sort(key=lambda item: (item["attraction_id"], item["parameter_id"]))
        return result

    @api.model
    def _get_pending_water_retests(self, date):
        return self._compute_pending_retests(date, self.env.company)

    # -- Guards -------------------------------------------------------------

    def _check_no_duplicate_closure(self, vals_list, exclude_by_index=None):
        seen = set()
        for vals in vals_list:
            closure_date = vals.get("closure_date")
            company_id = vals.get("company_id") or self.env.company.id
            if not closure_date:
                continue
            key = (closure_date, company_id)
            if key in seen:
                raise ValidationError(
                    _(
                        "A daily closure already exists for this date and company."
                    )
                )
            seen.add(key)
        if seen:
            dates = list({item[0] for item in seen})
            company_ids = list({item[1] for item in seen})
            existing = self.search(
                [
                    ("closure_date", "in", dates),
                    ("company_id", "in", company_ids),
                ]
            )
            for record in existing:
                key = (record.closure_date, record.company_id.id)
                if key in seen:
                    excluded = exclude_by_index or {}
                    if record.id in excluded.get(key, ()):
                        continue
                    raise ValidationError(
                        _(
                            "A daily closure already exists for this date and company."
                        )
                    )

    @api.model_create_multi
    def create(self, vals_list):
        self._check_no_duplicate_closure(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of a daily closure cannot be changed.")
                    )
        internal = self.env.context.get("waterpark_internal_write")
        if not internal:
            for record in self:
                if record.state == "validated":
                    raise ValidationError(
                        _("Validated closure: this record can no longer be changed.")
                    )
        if "closure_date" in vals:
            merged_list = []
            exclude_by_index = {}
            for record in self:
                merged = {
                    "closure_date": vals.get("closure_date", record.closure_date),
                    "company_id": record.company_id.id,
                }
                merged_list.append(merged)
                key = (merged["closure_date"], merged["company_id"])
                exclude_by_index.setdefault(key, set()).add(record.id)
            self._check_no_duplicate_closure(
                merged_list, exclude_by_index=exclude_by_index
            )
        return super().write(vals)

    def unlink(self):
        for record in self:
            if record.state == "validated":
                raise UserError(
                    _("A validated daily closure cannot be deleted.")
                )
        return super().unlink()

    def _check_manager(self, message):
        if not is_waterpark_manager(self.env):
            raise AccessError(message)

    # -- Buttons ------------------------------------------------------------

    def action_generate_today_checklists(self):
        self.ensure_one()
        self._check_manager(
            _("Only a park manager can generate the daily checklists.")
        )
        if self.state != "draft":
            raise ValidationError(
                _("Checklists can only be generated from a draft closure.")
            )
        self.env["waterpark.checklist.execution"].generate_daily_checklists(
            self.closure_date
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Checklist Executions"),
            "res_model": "waterpark.checklist.execution",
            "view_mode": "list,form",
            "domain": [
                ("execution_date", "=", self.closure_date),
                ("company_id", "=", self.company_id.id),
            ],
            "context": {},
        }

    def action_validate_closure(self):
        self.ensure_one()
        self._check_manager(
            _("Only a park manager can validate the daily closure.")
        )
        if self.state != "draft":
            raise ValidationError(
                _("Only a draft closure can be validated.")
            )
        executions = self._day_executions()
        water_tests = self._day_water_tests()
        incidents = self._day_incidents()

        messages = []

        # G1 - incomplete checklists
        g1_names = sorted(
            {
                ex.attraction_id.name
                for ex in executions
                if ex.state == "draft" and ex.attraction_id.name
            }
        )
        if g1_names:
            messages.append(
                _("G1 Incomplete checklists: %s") % ", ".join(g1_names)
            )

        # G2 - unresolved blocking opening
        g2_names = sorted(
            {
                ex.attraction_id.name
                for ex in executions
                if ex.state == "blocked" and ex.attraction_id.name
            }
        )
        if g2_names:
            messages.append(
                _("G2 Blocking opening unresolved: %s") % ", ".join(g2_names)
            )

        # G3 - out-of-range water not retested
        pending = self._compute_pending_retests(
            self.closure_date, self.company_id
        )
        if pending:
            couples = []
            for group in pending:
                attraction = self.env["waterpark.attraction"].browse(
                    group["attraction_id"]
                )
                parameter = self.env["waterpark.water.parameter"].browse(
                    group["parameter_id"]
                )
                couples.append(
                    "%s — %s" % (attraction.name or "", parameter.name or "")
                )
            couples.sort()
            messages.append(
                _("G3 Water out of range not retested: %s")
                % ", ".join(couples)
            )

        # G4 - open high/critical incident up to closure date
        critical_open = self.env["waterpark.incident"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "!=", "closed"),
                ("severity", "in", ("high", "critical")),
                ("incident_date", "<=", self.closure_date),
            ]
        )
        if critical_open:
            codes = sorted(inc.code for inc in critical_open if inc.code)
            messages.append(
                _("G4 Open critical incident: %s") % ", ".join(codes)
            )

        if messages:
            raise ValidationError(
                _("Closure validation refused:\n%s") % "\n".join(messages)
            )

        snapshot_vals = {
            "state": "validated",
            "validated_by": self.env.user.id,
            "validated_at": fields.Datetime.now(),
            "snapshot_attractions_open_count": len(
                [ex for ex in executions if ex.state == "done"]
            ),
            "snapshot_attractions_closed_count": len(
                [ex for ex in executions if ex.state == "closed"]
            ),
            "snapshot_checklists_incomplete_count": len(
                [ex for ex in executions if ex.state == "draft"]
            ),
            "snapshot_checklists_blocked_count": len(
                [ex for ex in executions if ex.state == "blocked"]
            ),
            "snapshot_water_tests_out_of_range_count": len(
                [test for test in water_tests if test.is_out_of_range]
            ),
            "snapshot_water_retests_pending_count": len(pending),
            "snapshot_incidents_open_count": len(
                [inc for inc in incidents if inc.state != "closed"]
            ),
            "snapshot_maintenances_due_count": self.env[
                "waterpark.maintenance.order"
            ].search_count(
                [
                    ("company_id", "=", self.company_id.id),
                    ("state", "in", ("requested", "planned")),
                    "|",
                    ("planned_date", "=", False),
                    ("planned_date", "<=", self.closure_date),
                ]
            ),
        }
        self.with_context(waterpark_internal_write=True).write(snapshot_vals)
        self.invalidate_recordset()
        return True

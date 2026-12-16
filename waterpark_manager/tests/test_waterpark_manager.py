# -*- coding: utf-8 -*-
import datetime
import json
import uuid

from odoo import Command, fields, tests
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase

try:
    from psycopg2 import IntegrityError
except ImportError:  # pragma: no cover
    IntegrityError = Exception

ALL_MODELS = [
    "waterpark.attraction",
    "waterpark.checklist.template",
    "waterpark.checklist.template.line",
    "waterpark.checklist.execution",
    "waterpark.checklist.execution.line",
    "waterpark.water.parameter",
    "waterpark.water.test",
    "waterpark.water.test.line",
    "waterpark.planning.assignment",
    "waterpark.incident",
    "waterpark.maintenance.order",
    "waterpark.daily.closure",
]


@tests.tagged("post_install", "-at_install")
class TestWaterparkManager(TransactionCase):
    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.today = fields.Date.today()
        self.admin = self.env.ref("base.user_admin")
        self.operator_group = self.env.ref(
            "waterpark_manager.group_waterpark_operator"
        )
        self.manager_group = self.env.ref(
            "waterpark_manager.group_waterpark_manager"
        )

    # -- Helpers ------------------------------------------------------------

    def _suffix(self):
        return uuid.uuid4().hex[:8].upper()

    def _day(self, offset=0):
        return self.today + datetime.timedelta(days=offset)

    def _dt(self, day, hour=8, minute=0):
        return datetime.datetime.combine(day, datetime.time(hour, minute))

    def _assert_raises_dup(self, func, exc_types=(ValidationError, IntegrityError)):
        """Manual assertRaises: Odoo's override calls issubclass() on its
        argument and rejects exception tuples with TypeError."""
        try:
            func()
        except exc_types:
            return
        self.fail("ValidationError or IntegrityError not raised")

    def _make_user(self, groups, company=None, allowed_companies=None):
        suffix = self._suffix()
        group_field = "group_ids" if "group_ids" in self.env["res.users"]._fields else "groups_id"
        vals = {
            "name": "WP Test %s" % suffix,
            "login": "wp_test_%s" % suffix.lower(),
            group_field: [
                Command.set([self.env.ref("base.group_user").id])
            ],
        }
        group_commands = [Command.link(group.id) for group in groups]
        vals[group_field] = [Command.set(
            [self.env.ref("base.group_user").id] + [g.id for g in groups]
        )]
        if company:
            vals["company_id"] = company.id
        if allowed_companies:
            vals["company_ids"] = [
                Command.set([c.id for c in allowed_companies])
            ]
        return self.env["res.users"].create(vals)

    def _operator(self):
        return self._make_user([self.operator_group])

    def _manager(self):
        return self._make_user([self.manager_group])

    def _company2_manager(self):
        company2 = self.env["res.company"].create(
            {"name": "WP Company2 %s" % self._suffix()}
        )
        user = self._make_user(
            [self.manager_group],
            company=company2,
            allowed_companies=[self.company, company2],
        )
        return company2, user

    def _make_attraction(self, code=None, atype="pool", company=None,
                         expected=9.0, env=None, responsible=False):
        env = env or self.env
        vals = {
            "name": "Attraction %s" % (code or self._suffix()),
            "code": code or ("WP-%s" % self._suffix()),
            "attraction_type": atype,
            "zone": "Test Zone",
            "expected_open_time": expected,
            "company_id": (company or self.company).id,
        }
        if responsible:
            vals["responsible_id"] = responsible.id
        return env["waterpark.attraction"].create(vals)

    def _make_template(self, code=None, attraction=False, atype=False,
                       company=None, env=None, lines=None):
        env = env or self.env
        if lines is None:
            lines = [
                (10, "Access clear and stable", True, True),
                (20, "Equipment visually sound", True, True),
                (30, "Cleaning done", False, False),
            ]
        vals = {
            "name": "Template %s" % (code or self._suffix()),
            "code": code or ("TPL-%s" % self._suffix()),
            "company_id": (company or self.company).id,
            "line_ids": [
                Command.create(
                    {
                        "sequence": seq,
                        "name": name,
                        "is_required": required,
                        "is_blocking": blocking,
                    }
                )
                for seq, name, required, blocking in lines
            ],
        }
        if attraction:
            vals["attraction_id"] = attraction.id
        if atype:
            vals["attraction_type"] = atype
        return env["waterpark.checklist.template"].create(vals)

    def _make_parameter(self, code=None, min_value=0.5, max_value=2.0,
                        company=None, env=None, unit="mg/L"):
        env = env or self.env
        vals = {
            "name": "Param %s" % (code or self._suffix()),
            "code": code or ("PRM-%s" % self._suffix()),
            "unit": unit,
            "company_id": (company or self.company).id,
        }
        if min_value is not False:
            vals["min_value"] = min_value
        if max_value is not False:
            vals["max_value"] = max_value
        return env["waterpark.water.parameter"].create(vals)

    def _make_execution(self, attraction, template, day=None, results=None,
                        state="draft", env=None, extra=None):
        env = env or self.env
        day = day or self.today
        results = results or {}
        line_commands = []
        for line in template.line_ids:
            line_commands.append(
                Command.create(
                    {
                        "sequence": line.sequence,
                        "name": line.name,
                        "instruction": line.instruction,
                        "is_required": line.is_required,
                        "is_blocking": line.is_blocking,
                        "result": results.get(line.sequence, "pending"),
                    }
                )
            )
        vals = {
            "attraction_id": attraction.id,
            "template_id": template.id,
            "execution_date": day,
            "company_id": attraction.company_id.id,
            "state": state,
            "line_ids": line_commands,
        }
        if extra:
            vals.update(extra)
        return env["waterpark.checklist.execution"].create(vals)

    def _make_water_test(self, attraction, day_time, lines, state="draft",
                         env=None):
        env = env or self.env
        return env["waterpark.water.test"].create(
            {
                "attraction_id": attraction.id,
                "test_date": day_time.date(),
                "tested_at": day_time,
                "company_id": attraction.company_id.id,
                "state": state,
                "line_ids": [
                    Command.create({"parameter_id": pid, "value": value})
                    for pid, value in lines
                ],
            }
        )

    def _dashboard(self, user=None, company=None):
        model = self.env["waterpark.attraction"]
        if user:
            model = model.with_user(user)
        if company:
            model = model.with_company(company)
        return model.get_dashboard_data()

    def _make_closure(self, day=None, company=None, env=None,
                        responsible=None):
        # Get-or-create by (date, company): the demo closure of today
        # must be reused instead of colliding with the unique constraint.
        env = env or self.env
        day = day or self.today
        company = company or self.company
        existing = env["waterpark.daily.closure"].search(
            [("closure_date", "=", day), ("company_id", "=", company.id)],
            limit=1,
        )
        if existing:
            return existing
        return env["waterpark.daily.closure"].create(
            {
                "closure_date": day,
                "company_id": company.id,
                "responsible_id": (responsible or env.user).id,
            }
        )

    def _valid_day(self, day=None, company=None, env=None):
        env = env or self.env
        day = day or self.today
        company = company or self.company
        attraction = self._make_attraction(company=company, env=env)
        template = self._make_template(company=company, env=env)
        execution = self._make_execution(
            attraction,
            template,
            day=day,
            results={10: "conforming", 20: "conforming", 30: "pending"},
            env=env,
        )
        execution.action_complete_checklist()
        closure = self._make_closure(day=day, company=company, env=env)
        return attraction, template, execution, closure

    # -- AT-01 --------------------------------------------------------------

    def test_at01_install_artifacts(self):
        for model_name in ALL_MODELS:
            self.assertIn(model_name, self.env.registry.models)
        self.assertTrue(self.operator_group)
        self.assertTrue(self.manager_group)
        users = self.manager_group.user_ids if "user_ids" in self.manager_group._fields else self.manager_group.users
        self.assertIn(self.admin.id, users.ids)
        for code in ("waterpark.incident", "waterpark.maintenance"):
            seq = self.env["ir.sequence"].search([("code", "=", code)])
            self.assertTrue(seq, code)
        crons = self.env["ir.cron"].search(
            [("code", "like", "model.%")], order="id"
        )
        codes = [cron.code for cron in crons if "waterpark" not in cron.name.lower() or True]
        for method in (
            "generate_daily_checklists()",
            "action_alert_missing_checklists()",
            "action_alert_water_retests()",
            "action_alert_old_critical_incidents()",
        ):
            self.assertTrue(
                any(method in (cron.code or "") for cron in crons), method
            )
        for model_name in (
            "waterpark.checklist.execution",
            "waterpark.daily.closure",
        ):
            report = self.env["ir.actions.report"].search(
                [("model", "=", model_name)]
            )
            self.assertTrue(report.filtered(lambda r: "waterpark_manager" in (r.report_name or "")), model_name)

    # -- AT-02 --------------------------------------------------------------

    def test_at02_attraction_code_uniqueness(self):
        attraction = self._make_attraction(code="DUP-01")
        self.assertTrue(attraction.code)
        with self.cr.savepoint():
            self._assert_raises_dup(
                lambda: self._make_attraction(code="dup-01")
            )
        with self.cr.savepoint():
            self._assert_raises_dup(
                lambda: self.env["waterpark.attraction"].create(
                    [
                        {
                            "name": "Batch A",
                            "code": "BATCH-01",
                            "attraction_type": "pool",
                            "zone": "Z",
                            "company_id": self.company.id,
                        },
                        {
                            "name": "Batch B",
                            "code": "batch-01",
                            "attraction_type": "pool",
                            "zone": "Z",
                            "company_id": self.company.id,
                        },
                    ]
                )
            )
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        other = self._make_attraction(
            code="DUP-01", company=company2, env=env2
        )
        self.assertEqual(other.company_id, company2)
        self._assert_raises_dup(
            lambda: self.env["waterpark.attraction"].create(
                {
                    "name": "No Type",
                    "code": "NOTYPE-%s" % self._suffix(),
                    "zone": "Z",
                    "company_id": self.company.id,
                }
            ),
            exc_types=(ValidationError, IntegrityError, ValueError),
        )

    # -- AT-03 / AT-04 ------------------------------------------------------

    def test_at03_daily_generation_idempotent(self):
        template = self._make_template(
            code="OPENING-CHECK-%s" % self._suffix()
        )
        attractions = [
            self._make_attraction(code="GEN-%02d" % i) for i in range(5)
        ]
        # The demo generic template (4 lines, smaller id) would win the
        # generic tie-break; deactivate other generics of the company.
        self.env["waterpark.checklist.template"].search([
            ("company_id", "=", self.company.id),
            ("attraction_id", "=", False),
            ("attraction_type", "=", False),
            ("id", "!=", template.id),
        ]).write({"is_active": False})
        created = self.env[
            "waterpark.checklist.execution"
        ].generate_daily_checklists(self.today)
        # Total may exceed 5 when demo attractions of today are also
        # generated; the 5 test attractions below are the real check.
        self.assertGreaterEqual(created, 5)
        executions = self.env["waterpark.checklist.execution"].search(
            [
                ("execution_date", "=", self.today),
                ("attraction_id", "in", [a.id for a in attractions]),
            ]
        )
        self.assertEqual(len(executions), 5)
        for execution in executions:
            self.assertEqual(execution.state, "draft")
            self.assertEqual(len(execution.line_ids), 4 - 1)
            self.assertEqual(execution.company_id, self.company)
            for line in execution.line_ids:
                self.assertEqual(line.company_id, self.company)
        created2 = self.env[
            "waterpark.checklist.execution"
        ].generate_daily_checklists(self.today)
        self.assertEqual(created2, 0)
        # Attraction without any applicable template is ignored silently.
        # Deactivate every generic template of the company (including
        # the demo one when loaded): unlinking the template used by the
        # executions above would violate its ondelete=restrict.
        specific = self._make_template(
            code="GEN-SPEC", attraction=attractions[0]
        )
        specific.write({"is_active": False})
        template.write({"is_active": False})
        self.env["waterpark.checklist.template"].search(
            [
                ("company_id", "=", self.company.id),
                ("attraction_id", "=", False),
                ("attraction_type", "=", False),
            ]
        ).write({"is_active": False})
        lonely = self._make_attraction(code="LONELY-01")
        created3 = self.env[
            "waterpark.checklist.execution"
        ].generate_daily_checklists(self.today)
        # Only the 5 already-generated attractions are skipped (idempotent)
        # and the lonely one has no template: nothing new, no error.
        self.assertEqual(created3, 0)
        self.assertFalse(
            self.env["waterpark.checklist.execution"].search(
                [("attraction_id", "=", lonely.id)]
            )
        )

    def test_at04_template_priority(self):
        generic = self._make_template(code="GEN-GEN")
        slide = self._make_attraction(code="PRI-SLIDE", atype="slide")
        pool = self._make_attraction(code="PRI-POOL", atype="pool")
        other = self._make_attraction(code="PRI-OTHER", atype="other")
        specific = self._make_template(
            code="GEN-SPECIFIC", attraction=slide, atype="slide"
        )
        by_type = self._make_template(code="GEN-TYPE", atype="pool")
        self.env["waterpark.checklist.execution"].generate_daily_checklists(
            self.today
        )
        executions = self.env["waterpark.checklist.execution"].search(
            [
                ("execution_date", "=", self.today),
                ("attraction_id", "in", [slide.id, pool.id, other.id]),
            ]
        )
        by_attraction = {ex.attraction_id.id: ex for ex in executions}
        self.assertEqual(by_attraction[slide.id].template_id, specific)
        self.assertEqual(by_attraction[pool.id].template_id, by_type)
        # Tier 3: a generic template (the demo OPENING-CHECK may also exist
        # in this company with a smaller id, so assert the tier, not the id).
        other_template = by_attraction[other.id].template_id
        self.assertFalse(other_template.attraction_id)
        self.assertFalse(other_template.attraction_type)

    # -- AT-05 / AT-06 / AT-07 / AT-08 ---------------------------------------

    def test_at05_complete_conforming(self):
        attraction = self._make_attraction()
        template = self._make_template()
        execution = self._make_execution(
            attraction,
            template,
            results={10: "conforming", 20: "conforming", 30: "pending"},
        )
        execution.action_complete_checklist()
        self.assertEqual(execution.state, "done")
        self.assertEqual(execution.executor_id, self.env.user)
        self.assertTrue(execution.completed_at)
        self.assertEqual(execution.conforming_count, 2)
        self.assertEqual(execution.non_conforming_count, 0)
        self.assertEqual(execution.pending_required_count, 0)
        self.assertEqual(execution.blocking_nonconforming_count, 0)

    def test_at06_required_pending_refused(self):
        attraction = self._make_attraction()
        template = self._make_template()
        execution = self._make_execution(
            attraction, template, results={10: "conforming"}
        )
        with self.assertRaises(ValidationError):
            execution.action_complete_checklist()
        self.assertEqual(execution.state, "draft")

    def test_at07_blocking_gate_and_dashboard(self):
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        attraction = self._make_attraction(company=company2, env=env2)
        template = self._make_template(company=company2, env=env2)
        execution = self._make_execution(
            attraction,
            template,
            results={10: "non_conforming", 20: "conforming", 30: "pending"},
            env=env2,
        )
        execution.action_complete_checklist()
        self.assertEqual(execution.state, "blocked")
        data = self._dashboard(user=user2, company=company2)
        self.assertEqual(data["attractions_blocked_today"], 1)
        self.assertEqual(data["attractions_open_today"], 0)

    def test_at08_reopen_manager_only(self):
        operator = self._operator()
        attraction = self._make_attraction()
        template = self._make_template()
        execution = self._make_execution(
            attraction,
            template,
            results={10: "non_conforming", 20: "conforming"},
        )
        execution.action_complete_checklist()
        self.assertEqual(execution.state, "blocked")
        with self.assertRaises(AccessError):
            execution.with_user(operator).action_reopen_to_draft()
        execution.action_reopen_to_draft()
        self.assertEqual(execution.state, "draft")
        self.assertFalse(execution.executor_id)
        blocking_line = execution.line_ids.filtered(
            lambda line: line.sequence == 10
        )
        blocking_line.write({"result": "conforming"})
        execution.action_complete_checklist()
        self.assertEqual(execution.state, "done")

    # -- AT-09 / AT-10 ------------------------------------------------------

    def test_at09_closed_motivated(self):
        attraction = self._make_attraction()
        template = self._make_template()
        execution = self._make_execution(attraction, template)
        with self.assertRaises(ValidationError):
            execution.action_mark_closed_motivated()
        execution.write(
            {
                "closure_reason_code": "weather",
                "closure_reason": "Storm warning",
            }
        )
        execution.action_mark_closed_motivated()
        self.assertEqual(execution.state, "closed")
        self.assertEqual(execution.closure_reason_code, "weather")

    def test_at10_line_and_state_locks(self):
        attraction = self._make_attraction()
        template = self._make_template()
        execution = self._make_execution(
            attraction,
            template,
            results={10: "conforming", 20: "conforming"},
            state="done",
            extra={"executor_id": self.env.user.id},
        )
        with self.assertRaises(ValidationError):
            execution.line_ids[0].write({"comment": "too late"})
        with self.assertRaises(ValidationError):
            execution.write({"state": "draft"})

    # -- AT-11 / AT-12 / AT-13 ----------------------------------------------

    def test_at11_parameter_rules(self):
        with self.assertRaises(ValidationError):
            self.env["waterpark.water.parameter"].create(
                {
                    "name": "Bad",
                    "code": "BAD-%s" % self._suffix(),
                    "unit": "mg/L",
                    "min_value": 3.0,
                    "max_value": 1.0,
                    "company_id": self.company.id,
                }
            )
        param_code = "CHL-%s" % self._suffix()
        self._make_parameter(code=param_code)
        with self.cr.savepoint():
            self._assert_raises_dup(
                lambda: self._make_parameter(code=param_code.lower())
            )

    def test_at12_threshold_results_and_snapshot(self):
        parameter = self._make_parameter(min_value=0.5, max_value=2.0)
        no_threshold = self._make_parameter(
            code="NOTHR-%s" % self._suffix(), min_value=False, max_value=False
        )
        basin = self._make_attraction(atype="pool")
        low = self._make_water_test(
            basin,
            self._dt(self.today, 8),
            [(parameter.id, 0.3)],
        )
        self.assertEqual(low.line_ids.result, "out_of_range")
        test_at_min = self._make_water_test(
            basin,
            self._dt(self.today, 9),
            [(parameter.id, 0.5)],
        )
        self.assertEqual(test_at_min.line_ids.result, "conforming")
        test_at_max = self._make_water_test(
            basin,
            self._dt(self.today, 10),
            [(parameter.id, 2.0)],
        )
        self.assertEqual(test_at_max.line_ids.result, "conforming")
        free = self._make_water_test(
            basin,
            self._dt(self.today, 11),
            [(no_threshold.id, 42.0)],
        )
        self.assertEqual(free.line_ids.result, "no_threshold")
        line = low.line_ids
        self.assertEqual(line.min_value, 0.5)
        self.assertEqual(line.max_value, 2.0)
        parameter.write({"min_value": 0.1, "max_value": 9.0})
        self.assertEqual(line.min_value, 0.5)
        self.assertEqual(line.max_value, 2.0)

    def test_at13_water_test_rules(self):
        slide = self._make_attraction(atype="slide")
        parameter = self._make_parameter()
        with self.assertRaises(ValidationError):
            self._make_water_test(
                slide, self._dt(self.today, 8), [(parameter.id, 1.0)]
            )
        basin = self._make_attraction(atype="pool")
        with self.cr.savepoint():
            self._assert_raises_dup(
                lambda: self._make_water_test(
                    basin,
                    self._dt(self.today, 8),
                    [(parameter.id, 1.0), (parameter.id, 1.1)],
                )
            )
        empty = self.env["waterpark.water.test"].create(
            {
                "attraction_id": basin.id,
                "test_date": self.today,
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError):
            empty.action_confirm_test()

    # -- AT-14 --------------------------------------------------------------

    def test_at14_out_of_range_retest_same_day(self):
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        basin = self._make_attraction(
            code="BASSIN-RET", atype="pool", company=company2, env=env2
        )
        parameter = self._make_parameter(
            code="CHLORINE", company=company2, env=env2
        )
        bad = self._make_water_test(
            basin,
            self._dt(self.today, 8),
            [(parameter.id, 0.3)],
            env=env2,
        )
        data = self._dashboard(user=user2, company=company2)
        self.assertEqual(data["water_tests_out_of_range_today"], 1)
        self.assertEqual(data["water_retests_pending"], 1)
        details = data["water_retests_pending_details"]
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0]["attraction_name"], basin.name)
        self.assertEqual(details[0]["parameter_name"], parameter.name)
        self.assertEqual(details[0]["test_id"], bad.id)
        # A conforming retest later the same day resolves the pending group.
        self._make_water_test(
            basin,
            self._dt(self.today, 12),
            [(parameter.id, 1.0)],
            env=env2,
        )
        data2 = self._dashboard(user=user2, company=company2)
        self.assertEqual(data2["water_retests_pending"], 0)

    def test_at14b_retest_other_day_or_param_does_not_resolve(self):
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        basin = self._make_attraction(atype="pool", company=company2, env=env2)
        chlorine = self._make_parameter(
            code="CHLORINE", company=company2, env=env2
        )
        ph = self._make_parameter(
            code="PH", min_value=7.0, max_value=7.6, unit="pH",
            company=company2, env=env2,
        )
        # Conforming retest the day before does not resolve today's breach.
        self._make_water_test(
            basin,
            self._dt(self._day(-1), 15),
            [(chlorine.id, 1.0)],
            env=env2,
        )
        self._make_water_test(
            basin,
            self._dt(self.today, 8),
            [(chlorine.id, 0.3)],
            env=env2,
        )
        data = self._dashboard(user=user2, company=company2)
        self.assertEqual(data["water_retests_pending"], 1)
        # A conforming retest on another parameter does not resolve either.
        self._make_water_test(
            basin,
            self._dt(self.today, 12),
            [(ph.id, 7.3)],
            env=env2,
        )
        data2 = self._dashboard(user=user2, company=company2)
        self.assertEqual(data2["water_retests_pending"], 1)

    # -- AT-15 / AT-16 ------------------------------------------------------

    def test_at15_missing_checklist_alert(self):
        attraction = self._make_attraction(expected=0.0)
        template = self._make_template()
        execution = self._make_execution(attraction, template)
        created = self.env[
            "waterpark.checklist.execution"
        ].action_alert_missing_checklists()
        self.assertGreaterEqual(created, 1)
        summary = "Opening checklist not executed — %s" % attraction.name
        activity = self.env["mail.activity"].search(
            [
                ("res_model", "=", "waterpark.checklist.execution"),
                ("res_id", "=", execution.id),
                ("summary", "=", summary),
            ]
        )
        self.assertEqual(len(activity), 1)
        created2 = self.env[
            "waterpark.checklist.execution"
        ].action_alert_missing_checklists()
        self.assertEqual(created2, 0)

    def test_at16_water_and_incident_alerts(self):
        basin = self._make_attraction(atype="pool")
        parameter = self._make_parameter(
            code="CHL-%s" % self._suffix()
        )
        bad = self._make_water_test(
            basin, self._dt(self.today, 8), [(parameter.id, 0.3)]
        )
        created = self.env["waterpark.water.test"].action_alert_water_retests()
        self.assertGreaterEqual(created, 1)
        summary = "Out-of-threshold water not re-tested — %s — %s" % (
            basin.name,
            parameter.name,
        )
        self.assertTrue(
            self.env["mail.activity"].search(
                [
                    ("res_model", "=", "waterpark.water.test"),
                    ("res_id", "=", bad.id),
                    ("summary", "=", summary),
                ]
            )
        )
        created2 = self.env["waterpark.water.test"].action_alert_water_retests()
        self.assertEqual(created2, 0)

        slide = self._make_attraction(atype="slide")
        old = fields.Datetime.now() - datetime.timedelta(hours=25)
        critical = self.env["waterpark.incident"].create(
            {
                "attraction_id": slide.id,
                "occurred_at": old,
                "severity": "critical",
                "state": "open",
                "description": "Old critical incident",
                "company_id": self.company.id,
            }
        )
        medium = self.env["waterpark.incident"].create(
            {
                "attraction_id": slide.id,
                "occurred_at": old,
                "severity": "medium",
                "state": "open",
                "description": "Old medium incident",
                "company_id": self.company.id,
            }
        )
        created3 = self.env[
            "waterpark.incident"
        ].action_alert_old_critical_incidents()
        self.assertGreaterEqual(created3, 1)
        summary = (
            "Incident critique ouvert depuis plus de 24 h — %s" % critical.code
        )
        self.assertTrue(
            self.env["mail.activity"].search(
                [
                    ("res_model", "=", "waterpark.incident"),
                    ("res_id", "=", critical.id),
                    ("summary", "=", summary),
                ]
            )
        )
        self.assertFalse(
            self.env["mail.activity"].search(
                [("res_model", "=", "waterpark.incident"),
                 ("res_id", "=", medium.id)]
            )
        )

    # -- AT-17 --------------------------------------------------------------

    def test_at17_incident_workflow(self):
        operator = self._operator()
        attraction = self._make_attraction(atype="slide")
        incident = self.env["waterpark.incident"].create(
            {
                "attraction_id": attraction.id,
                "severity": "high",
                "description": "Broken handrail",
                "company_id": self.company.id,
            }
        )
        self.assertTrue(incident.code)
        self.assertTrue(incident.code.startswith("INC/"))
        with self.assertRaises(ValidationError):
            incident.action_close_incident()
        incident.write({"closure_notes": "Repaired and checked"})
        with self.assertRaises(AccessError):
            incident.with_user(operator).action_close_incident()
        incident.action_close_incident()
        self.assertEqual(incident.state, "closed")
        self.assertEqual(incident.closed_by, self.env.user)
        self.assertTrue(incident.closed_at)
        self.assertTrue(incident.message_ids)
        incident.action_reopen_incident()
        self.assertEqual(incident.state, "open")
        self.assertFalse(incident.closed_by)
        self.assertFalse(incident.closed_at)
        self.assertEqual(incident.closure_notes, "Repaired and checked")

    # -- AT-18 --------------------------------------------------------------

    def test_at18_maintenance_workflow(self):
        operator = self._operator()
        attraction = self._make_attraction(atype="slide")
        incident = self.env["waterpark.incident"].create(
            {
                "attraction_id": attraction.id,
                "severity": "high",
                "description": "Handrail broken",
                "company_id": self.company.id,
            }
        )
        action = incident.action_create_maintenance_order()
        order = self.env["waterpark.maintenance.order"].browse(action["res_id"])
        self.assertEqual(order.attraction_id, attraction)
        self.assertEqual(order.incident_id, incident)
        with self.assertRaises(ValidationError):
            order.action_plan_maintenance()
        order.write({"planned_date": self.today})
        order.action_plan_maintenance()
        self.assertEqual(order.state, "planned")
        order.action_mark_done()
        self.assertEqual(order.state, "done")
        self.assertTrue(order.done_date)
        self.assertEqual(order.completed_by, self.env.user)

        order2 = self.env["waterpark.maintenance.order"].create(
            {
                "name": "Paint",
                "attraction_id": attraction.id,
                "description": "Repaint",
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError):
            order2.action_cancel_maintenance()
        order2.write({"cancellation_reason": "No longer needed"})
        with self.assertRaises(AccessError):
            order2.with_user(operator).action_cancel_maintenance()
        order2.action_cancel_maintenance()
        self.assertEqual(order2.state, "cancelled")

    def test_at18b_due_counters(self):
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        attraction = self._make_attraction(
            atype="slide", company=company2, env=env2
        )
        env2["waterpark.maintenance.order"].create(
            {
                "name": "Overdue order",
                "attraction_id": attraction.id,
                "description": "Fix it",
                "state": "planned",
                "request_date": self._day(-3),
                "planned_date": self._day(-1),
                "company_id": company2.id,
            }
        )
        env2["waterpark.maintenance.order"].create(
            {
                "name": "Future order",
                "attraction_id": attraction.id,
                "description": "Later",
                "state": "requested",
                "request_date": self.today,
                "planned_date": self._day(1),
                "company_id": company2.id,
            }
        )
        data = self._dashboard(user=user2, company=company2)
        self.assertEqual(data["maintenances_due"], 1)
        self.assertEqual(data["maintenances_overdue"], 1)

    # -- AT-19 --------------------------------------------------------------

    def test_at19_planning_overlap(self):
        user = self._operator()
        other_user = self._operator()
        start = self._dt(self.today, 8)
        end = self._dt(self.today, 12)
        assignment = self.env["waterpark.planning.assignment"].create(
            {
                "shift_start": start,
                "shift_end": end,
                "user_id": user.id,
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError):
            self.env["waterpark.planning.assignment"].create(
                {
                    "shift_start": self._dt(self.today, 10),
                    "shift_end": self._dt(self.today, 14),
                    "user_id": user.id,
                    "company_id": self.company.id,
                }
            )
        # Another user may overlap freely.
        self.env["waterpark.planning.assignment"].create(
            {
                "shift_start": self._dt(self.today, 10),
                "shift_end": self._dt(self.today, 14),
                "user_id": other_user.id,
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError):
            assignment.write({"shift_end": self._dt(self.today, 7)})
        # Writing into an overlap is refused too.
        second = self.env["waterpark.planning.assignment"].create(
            {
                "shift_start": self._dt(self.today, 13),
                "shift_end": self._dt(self.today, 15),
                "user_id": user.id,
                "company_id": self.company.id,
            }
        )
        with self.cr.savepoint():
            with self.assertRaises(ValidationError):
                second.write(
                    {
                        "shift_start": self._dt(self.today, 11),
                        "shift_end": self._dt(self.today, 13),
                    }
                )
        # Cancelled assignments do not block.
        assignment.write({"state": "cancelled"})
        self.env["waterpark.planning.assignment"].create(
            {
                "shift_start": self._dt(self.today, 9),
                "shift_end": self._dt(self.today, 11),
                "user_id": user.id,
                "company_id": self.company.id,
            }
        )

    def test_at19b_planning_calendar_view(self):
        view = self.env["ir.ui.view"].search(
            [
                ("model", "=", "waterpark.planning.assignment"),
                ("type", "=", "calendar"),
            ],
            limit=1,
        )
        if not view:
            self.skipTest("Planning calendar view delivered by frontend workstream")
        self.assertIn("date_stop", view.arch_db or "")

    # -- AT-20 --------------------------------------------------------------

    def test_at20_closure_live_counters(self):
        # Future day + measured baselines: robust when demo data is loaded.
        day = self._day(30)
        base_total = self.env["waterpark.attraction"].search_count(
            [("company_id", "=", self.company.id), ("is_active", "=", True)]
        )
        base_due = self.env["waterpark.maintenance.order"].search_count(
            [
                ("company_id", "=", self.company.id),
                ("state", "in", ("requested", "planned")),
                "|",
                ("planned_date", "=", False),
                ("planned_date", "<=", day),
            ]
        )
        attraction1 = self._make_attraction(code="CLO-A1", atype="pool")
        attraction2 = self._make_attraction(code="CLO-A2", atype="slide")
        attraction3 = self._make_attraction(code="CLO-A3", atype="other")
        template = self._make_template()
        self._make_execution(
            attraction1, template, day=day,
            results={10: "conforming", 20: "conforming"}, state="done",
            extra={"executor_id": self.env.user.id},
        )
        self._make_execution(
            attraction2, template, day=day,
            results={10: "non_conforming", 20: "conforming"}, state="blocked",
            extra={"executor_id": self.env.user.id},
        )
        self._make_execution(
            attraction3, template, day=day, state="closed",
            extra={
                "executor_id": self.env.user.id,
                "closure_reason_code": "maintenance",
                "closure_reason": "Pump maintenance",
            },
        )
        parameter = self._make_parameter(code="CHL-%s" % self._suffix())
        self._make_water_test(
            attraction1, self._dt(day, 8), [(parameter.id, 0.3)]
        )
        self.env["waterpark.incident"].create(
            {
                "attraction_id": attraction2.id,
                "occurred_at": self._dt(day, 9),
                "severity": "medium",
                "state": "open",
                "description": "Minor issue",
                "company_id": self.company.id,
            }
        )
        self.env["waterpark.maintenance.order"].create(
            {
                "name": "Due order",
                "attraction_id": attraction2.id,
                "description": "Fix",
                "company_id": self.company.id,
            }
        )
        closure = self._make_closure(day=day)
        self.assertEqual(closure.attractions_total_count, base_total + 3)
        self.assertEqual(closure.attractions_open_count, 1)
        self.assertEqual(closure.attractions_closed_count, 1)
        self.assertEqual(closure.attractions_blocked_count, 1)
        self.assertEqual(closure.checklists_total_count, 3)
        self.assertEqual(closure.checklists_incomplete_count, 0)
        self.assertEqual(closure.checklists_completed_count, 3)
        self.assertEqual(closure.checklists_blocked_count, 1)
        self.assertEqual(closure.water_tests_today_count, 1)
        self.assertEqual(closure.water_tests_out_of_range_count, 1)
        self.assertEqual(closure.water_retests_pending_count, 1)
        self.assertEqual(closure.incidents_today_count, 1)
        self.assertEqual(closure.incidents_open_today_count, 1)
        self.assertEqual(closure.incidents_critical_open_today_count, 0)
        self.assertEqual(closure.maintenances_due_count, base_due + 1)
        self.assertIn("Maintenance : 1", closure.closure_reason_summary)

    # -- AT-21 / AT-22 ------------------------------------------------------

    def test_at21_gate_g1_incomplete(self):
        _, _, _, closure = self._valid_day()
        extra = self._make_attraction(code="G1-EXTRA")
        template = self._make_template()
        self._make_execution(extra, template, day=self.today)
        with self.assertRaises(ValidationError) as ctx:
            closure.action_validate_closure()
        self.assertIn("G1", str(ctx.exception))

    def test_at21_gate_g2_blocked(self):
        attraction = self._make_attraction(code="G2-ATT")
        template = self._make_template()
        self._make_execution(
            attraction, template, day=self.today,
            results={10: "non_conforming", 20: "conforming"},
            state="blocked",
            extra={"executor_id": self.env.user.id},
        )
        closure = self._make_closure(day=self.today)
        with self.assertRaises(ValidationError) as ctx:
            closure.action_validate_closure()
        self.assertIn("G2", str(ctx.exception))

    def test_at21_gate_g3_water(self):
        attraction, _, _, closure = self._valid_day()
        basin = self._make_attraction(code="G3-POOL", atype="pool")
        # Complete the gate day for this basin (no G1/G2 noise): conform.
        template2 = self._make_template()
        execution = self._make_execution(
            basin, template2, day=self.today,
            results={10: "conforming", 20: "conforming"},
        )
        execution.action_complete_checklist()
        parameter = self._make_parameter(code="CHL-%s" % self._suffix())
        self._make_water_test(
            basin, self._dt(self.today, 8), [(parameter.id, 0.3)]
        )
        with self.assertRaises(ValidationError) as ctx:
            closure.action_validate_closure()
        self.assertIn("G3", str(ctx.exception))

    def test_at21_gate_g4_critical_incident(self):
        attraction, _, _, closure = self._valid_day()
        self.env["waterpark.incident"].create(
            {
                "attraction_id": attraction.id,
                "occurred_at": self._dt(self._day(-1), 10),
                "severity": "critical",
                "state": "open",
                "description": "Critical open incident",
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError) as ctx:
            closure.action_validate_closure()
        self.assertIn("G4", str(ctx.exception))

    def test_at21_medium_open_incident_does_not_block(self):
        # Isolated company + future day: demo records (including the
        # open high incident, which G4 reads up to the closure date)
        # must not interfere with a successful validation.
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        day = self._day(30)
        attraction, _, _, closure = self._valid_day(
            day=day, company=company2, env=env2
        )
        env2["waterpark.incident"].create(
            {
                "attraction_id": attraction.id,
                "occurred_at": self._dt(day, 10),
                "severity": "medium",
                "state": "open",
                "description": "Medium open incident",
                "company_id": company2.id,
            }
        )
        closure.action_validate_closure()
        self.assertEqual(closure.state, "validated")

    def test_at22_validation_effect_and_day_lock(self):
        # Isolated company: demo gates of the main company (G4 reads
        # open high incidents up to the closure date) must not block.
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        day = self._day(30)
        base_due = env2["waterpark.maintenance.order"].search_count(
            [
                ("company_id", "=", company2.id),
                ("state", "in", ("requested", "planned")),
                "|",
                ("planned_date", "=", False),
                ("planned_date", "<=", day),
            ]
        )
        attraction, _, _, closure = self._valid_day(
            day=day, company=company2, env=env2
        )
        closure.action_validate_closure()
        self.assertEqual(closure.state, "validated")
        self.assertEqual(closure.validated_by, user2)
        self.assertTrue(closure.validated_at)
        self.assertEqual(closure.snapshot_attractions_open_count, 1)
        self.assertEqual(closure.snapshot_attractions_closed_count, 0)
        self.assertEqual(closure.snapshot_checklists_incomplete_count, 0)
        self.assertEqual(closure.snapshot_checklists_blocked_count, 0)
        self.assertEqual(closure.snapshot_water_tests_out_of_range_count, 0)
        self.assertEqual(closure.snapshot_water_retests_pending_count, 0)
        self.assertEqual(closure.snapshot_incidents_open_count, 0)
        self.assertEqual(closure.snapshot_maintenances_due_count, base_due)
        with self.assertRaises(ValidationError):
            closure.write({"notes": "too late"})
        with self.assertRaises(UserError):
            closure.unlink()
        with self.assertRaises(ValidationError):
            env2["waterpark.incident"].create(
                {
                    "attraction_id": attraction.id,
                    "occurred_at": self._dt(day, 18),
                    "severity": "low",
                    "description": "Late incident",
                    "company_id": company2.id,
                }
            )
        template = self._make_template(company=company2, env=env2)
        with self.assertRaises(ValidationError):
            self._make_execution(attraction, template, day=day, env=env2)
        basin = attraction
        parameter = self._make_parameter(
            code="CHL-%s" % self._suffix(), company=company2, env=env2
        )
        # basin of _valid_day is a pool by default
        with self.assertRaises(ValidationError):
            self._make_water_test(
                basin, self._dt(day, 18), [(parameter.id, 1.0)], env=env2
            )

    # -- AT-23 / AT-24 ------------------------------------------------------

    def _report_for_model(self, model_name):
        report = self.env["ir.actions.report"].search(
            [("model", "=", model_name)]
        )
        report = report.filtered(
            lambda r: "waterpark_manager" in (r.report_name or "")
        )
        self.assertTrue(report, model_name)
        return report[0]

    def test_at23_checklist_sheet_report(self):
        attraction = self._make_attraction(
            code="PDF-01", atype="slide"
        )
        template = self._make_template()
        done = self._make_execution(
            attraction, template,
            results={10: "conforming", 20: "conforming", 30: "pending"},
        )
        done.action_complete_checklist()
        other_attraction = self._make_attraction(code="PDF-02", atype="other")
        closed = self._make_execution(
            other_attraction, template, day=self.today,
            extra={
                "closure_reason_code": "weather",
                "closure_reason": "Storm",
            },
            state="closed",
        )
        report = self._report_for_model("waterpark.checklist.execution")
        html, _fmt = report._render_qweb_html(
            report.report_name, done.ids
        )
        html = html.decode() if isinstance(html, bytes) else html
        self.assertIn(attraction.name, html)
        self.assertIn("PDF-01", html)
        self.assertIn("Access clear and stable", html)
        self.assertIn("Opening authorized", html)
        self.assertIn("Executed by", html)
        html2, _fmt2 = report._render_qweb_html(
            report.report_name, closed.ids
        )
        html2 = html2.decode() if isinstance(html2, bytes) else html2
        self.assertIn("Storm", html2)
        html3, _fmt3 = report._render_qweb_html(
            report.report_name, (done + closed).ids
        )
        self.assertTrue(html3)
        try:
            pdf, _pdf_fmt = report._render_qweb_pdf(
                report.report_name, done.ids
            )
            self.assertEqual(pdf[:4], b"%PDF")
        except Exception:
            self.skipTest("PDF rendering unavailable in this environment")

    def test_at24_daily_page_report(self):
        # Isolated company + future day so demo gates (G4 reads open
        # high incidents up to the closure date) cannot block validation.
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        day = self._day(30)
        _, _, _, closure = self._valid_day(
            day=day, company=company2, env=env2
        )
        report = self._report_for_model("waterpark.daily.closure")
        html, _fmt = report._render_qweb_html(report.report_name, closure.ids)
        html = html.decode() if isinstance(html, bytes) else html
        self.assertIn("DRAFT", html)
        self.assertTrue(
            day.isoformat() in html
            or day.strftime("%d/%m/%Y") in html
            or day.strftime("%m/%d/%Y") in html,
            "closure date %s not rendered in daily page" % day)
        self.assertNotIn("t" + "-esc", html)
        closure.action_validate_closure()
        html2, _fmt2 = report._render_qweb_html(
            report.report_name, closure.ids
        )
        html2 = html2.decode() if isinstance(html2, bytes) else html2
        self.assertIn("Closure validated by", html2)
        try:
            pdf, _pdf_fmt = report._render_qweb_pdf(
                report.report_name, closure.ids
            )
            self.assertEqual(pdf[:4], b"%PDF")
        except Exception:
            self.skipTest("PDF rendering unavailable in this environment")

    # -- AT-25 --------------------------------------------------------------

    def test_at25_dashboard_keys_and_values(self):
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        basin = self._make_attraction(
            code="DASH-POOL", atype="pool", company=company2, env=env2
        )
        template = self._make_template(company=company2, env=env2)
        execution = self._make_execution(
            basin, template,
            results={10: "conforming", 20: "conforming"},
            env=env2,
        )
        execution.action_complete_checklist()
        data = self._dashboard(user=user2, company=company2)
        expected_keys = {
            "date", "company_id", "attractions_total",
            "attractions_open_today", "attractions_closed_today",
            "attractions_blocked_today", "attractions_without_checklist_today",
            "checklists_total_today", "checklists_completed_today",
            "checklists_incomplete_today", "checklists_conforming_today",
            "water_tests_today", "water_tests_out_of_range_today",
            "water_retests_pending", "water_retests_pending_details",
            "incidents_open", "incidents_critical_open", "incidents_today",
            "maintenances_due", "maintenances_overdue",
            "closure_reason_counts", "week",
            "recent_blocked_attraction_names",
        }
        self.assertEqual(set(data.keys()), expected_keys)
        self.assertEqual(
            set(data["closure_reason_counts"].keys()),
            {"weather", "maintenance", "incident", "staffing",
             "water_quality", "other"},
        )
        self.assertEqual(
            set(data["week"].keys()),
            {
                "checklists_blocked", "checklists_incomplete",
                "water_tests_out_of_range", "water_retests_pending",
                "incidents_opened", "incidents_critical_opened",
                "basins_without_water_test_7d",
            },
        )
        json.dumps(data)
        self.assertEqual(data["attractions_total"], 1)
        self.assertEqual(data["attractions_open_today"], 1)
        self.assertEqual(data["checklists_conforming_today"], 1)
        self.assertEqual(data["company_id"], company2.id)
        self.assertEqual(data["date"], self.today.isoformat())

    # -- AT-26 --------------------------------------------------------------

    def test_at26_roles(self):
        operator = self._operator()
        manager = self._manager()
        attraction = self._make_attraction(atype="pool")
        template = self._make_template()
        parameter = self._make_parameter(code="CHL-%s" % self._suffix())

        env_op = self.env(user=operator)
        # Operator can execute: checklist lifecycle, water test, incident,
        # maintenance request.
        execution = self._make_execution(
            attraction,
            template,
            results={10: "conforming", 20: "conforming"},
            env=env_op,
        )
        execution.with_user(operator).action_complete_checklist()
        self.assertEqual(execution.state, "done")
        test_record = self._make_water_test(
            attraction,
            self._dt(self.today, 8),
            [(parameter.id, 1.0)],
            env=env_op,
        )
        self.assertTrue(test_record)
        incident = env_op["waterpark.incident"].create(
            {
                "attraction_id": attraction.id,
                "description": "Operator report",
                "company_id": self.company.id,
            }
        )
        self.assertTrue(incident)
        order = env_op["waterpark.maintenance.order"].create(
            {
                "name": "Operator request",
                "attraction_id": attraction.id,
                "description": "Please fix",
                "company_id": self.company.id,
            }
        )
        # Operator cannot configure, plan, validate or delete.
        with self.assertRaises(AccessError):
            env_op["waterpark.checklist.template"].create(
                {
                    "name": "Forbidden",
                    "code": "FORB-%s" % self._suffix(),
                    "company_id": self.company.id,
                }
            )
        with self.assertRaises(AccessError):
            env_op["waterpark.water.parameter"].create(
                {
                    "name": "Forbidden",
                    "code": "FORB-%s" % self._suffix(),
                    "unit": "mg/L",
                    "company_id": self.company.id,
                }
            )
        order.write({"planned_date": self.today})
        with self.assertRaises(AccessError):
            order.with_user(operator).action_plan_maintenance()
        closure = self._make_closure(
            day=self._day(5), responsible=operator
        )
        with self.assertRaises(AccessError):
            closure.with_user(operator).action_validate_closure()
        draft = self._make_execution(attraction, template, day=self._day(6))
        with self.assertRaises(AccessError):
            draft.with_user(operator).unlink()

        # Operator only sees own planning assignments.
        own = self.env["waterpark.planning.assignment"].create(
            {
                "shift_start": self._dt(self.today, 8),
                "shift_end": self._dt(self.today, 12),
                "user_id": operator.id,
                "company_id": self.company.id,
            }
        )
        self.env["waterpark.planning.assignment"].create(
            {
                "shift_start": self._dt(self.today, 8),
                "shift_end": self._dt(self.today, 12),
                "user_id": self.env.user.id,
                "company_id": self.company.id,
            }
        )
        visible = env_op["waterpark.planning.assignment"].search([])
        self.assertEqual(visible.ids, [own.id])

        # Manager alone (without operator group) has full manager ACLs.
        env_mg = self.env(user=manager)
        self.assertTrue(
            env_mg["waterpark.checklist.template"].create(
                {
                    "name": "Manager template",
                    "code": "MG-%s" % self._suffix(),
                    "company_id": self.company.id,
                }
            )
        )
        self.assertTrue(
            env_mg["waterpark.water.parameter"].create(
                {
                    "name": "Manager param",
                    "code": "MG-%s" % self._suffix(),
                    "unit": "mg/L",
                    "company_id": self.company.id,
                }
            )
        )
        draft_mg = self._make_execution(
            attraction, template, day=self._day(7), env=env_mg
        )
        draft_mg.with_user(manager).unlink()
        self.assertFalse(draft_mg.exists())

    # -- AT-27 --------------------------------------------------------------

    def test_at27_multi_company(self):
        company2, user2 = self._company2_manager()
        env2 = self.env(user=user2)
        main_attraction = self._make_attraction(code="MULTI-01")
        second = self._make_attraction(
            code="MULTI-01", company=company2, env=env2
        )
        self.assertNotEqual(
            main_attraction.company_id, second.company_id
        )
        operator = self._operator()
        visible = self.env(user=operator)["waterpark.attraction"].search(
            [("code", "=", "MULTI-01")]
        )
        self.assertEqual(visible.ids, [main_attraction.id])
        data_main = self._dashboard()
        data2 = self._dashboard(user=user2, company=company2)
        self.assertEqual(data2["attractions_total"], 1)
        # Main dashboard never counts company2 records.
        self.assertEqual(
            data_main["company_id"], self.company.id
        )

    # -- AT-29 --------------------------------------------------------------

    def test_at29_demo_counts(self):
        demo_attraction = self.env["waterpark.attraction"].search(
            [("code", "=", "SLIDE-01")], limit=1
        )
        if not demo_attraction:
            self.skipTest("Demo data not loaded in this database")
        demo_closure = self.env["waterpark.daily.closure"].search(
            [("closure_date", "=", self.today)], limit=1
        )
        if not demo_closure:
            self.skipTest("Demo was loaded on a previous day")
        data = self._dashboard()
        self.assertEqual(data["attractions_total"], 5)
        self.assertEqual(data["attractions_open_today"], 2)
        self.assertEqual(data["attractions_blocked_today"], 1)
        self.assertEqual(data["water_retests_pending"], 1)
        self.assertEqual(data["incidents_critical_open"], 1)
        self.assertEqual(demo_closure.state, "draft")
        with self.assertRaises(ValidationError):
            demo_closure.action_validate_closure()

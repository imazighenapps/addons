# -*- coding: utf-8 -*-
"""Acceptance tests AT-01 -> AT-30 (backend scope).

AT-02 is a pipeline install/uninstall check, not a TransactionCase.
AT-23 renders the frontend-owned report when it is present and skips
cleanly when the frontend agent has not provided it yet.
AT-27 checks demo records when demo data was loaded, skips otherwise.
"""
from datetime import timedelta
from pathlib import Path

try:
    from psycopg2 import IntegrityError
except ImportError:  # pragma: no cover - psycopg (v3) stacks
    from psycopg import errors as _pg_errors

    IntegrityError = _pg_errors.IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged

Command = fields.Command


@tagged("post_install", "-at_install")
class TestDamageRestorationManager(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls._make_partner("AT Client Principal")
        cls.payer = cls._make_partner("AT Payeur Distinct")
        cls.other_partner = cls._make_partner("AT Client Secondaire")
        cls.service_product = cls.env["product.template"].create({
            "name": "AT Service Restoration",
            "type": "service",
            "list_price": 25.0,
        }).product_variant_id
        cls._ensure_sales_journal_and_income_account()
        cls.plain_user = cls._make_user(
            "at_plain_user", cls.env.ref(
                "damage_restoration_manager.group_restoration_user"))
        cls.manager_user = cls._make_user(
            "at_manager_user", cls.env.ref(
                "damage_restoration_manager.group_restoration_manager"))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @classmethod
    def _make_partner(cls, name):
        return cls.env["res.partner"].create({
            "name": name,
            "customer_rank": 1,
            "email": "%s@example.com" % name.lower().replace(" ", "."),
        })

    @classmethod
    def _set_groups(cls, user, groups):
        """Add groups using whichever field name this version exposes.

        The given groups are unioned with the groups the user already
        has (notably the internal-user group assigned by default), so
        a test user keeps standard internal access on every version.
        """
        users_fields = cls.env["res.users"]._fields
        if "groups_id" in users_fields:
            field_name = "groups_id"
        elif "group_ids" in users_fields:
            field_name = "group_ids"
        else:  # pragma: no cover - unknown future rename
            raise AssertionError("No known groups field on res.users")
        if isinstance(groups, (list, tuple)):
            group_ids = [
                group_id for group in groups
                for group_id in (group.ids if hasattr(group, "ids") else [group])]
        else:
            group_ids = list(groups.ids)
        merged_ids = sorted(set(user[field_name].ids) | set(group_ids))
        user.write({field_name: [Command.set(merged_ids)]})

    @classmethod
    def _make_user(cls, login, groups, company=None):
        company = company or cls.company
        user = cls.env["res.users"].create({
            "name": login.replace("_", " ").title(),
            "login": "%s@example.com" % login,
            "company_id": company.id,
            "company_ids": [Command.set([company.id])],
        })
        cls._set_groups(user, groups)
        return user

    @classmethod
    def _ensure_sales_journal_and_income_account(cls):
        company = cls.company
        journal = cls.env["account.journal"].search([
            ("type", "=", "sale"),
            ("company_id", "=", company.id),
        ], limit=1)
        if not journal:
            cls.env["account.journal"].create({
                "name": "Restoration Test Sales",
                "code": "RTST",
                "type": "sale",
                "company_id": company.id,
            })
        accounts = cls.env["account.account"].search([
            ("company_ids", "=", company.id),
        ])

        def _is_income(account):
            if account._fields.get("internal_group") \
                    and account.internal_group == "income":
                return True
            account_type = getattr(account, "account_type", False) \
                or getattr(account, "type", False)
            return account_type in ("income", "income_other", "revenue")

        if not accounts.filtered(_is_income):
            vals = {
                "name": "Restoration Test Income",
                "code": "999010",
                "company_ids": [(6, 0, [company.id])],
            }
            if "account_type" in cls.env["account.account"]._fields:
                vals["account_type"] = "income"
            else:
                vals["type"] = "income"
            cls.env["account.account"].create(vals)

    def _now(self):
        return fields.Datetime.now()

    def _days_ago(self, days, hours=0):
        return self._now() - timedelta(days=days, hours=hours)

    def _make_company(self, name):
        company = self.env["res.company"].create({"name": name})
        self.env.user.write({"company_ids": [Command.link(company.id)]})
        return company

    def _make_job(self, **vals):
        values = {
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "incident_type": "water",
            "incident_date": self._days_ago(5),
            "urgency": "normal",
        }
        values.update(vals)
        return self.env["restoration.job"].create(values)

    def _make_equipment(self, serial, **vals):
        values = {
            "name": "Équipement %s" % serial,
            "serial_number": serial,
            "company_id": self.company.id,
            "category": "dehumidifier",
            "depot": "Dépôt principal",
        }
        values.update(vals)
        return self.env["restoration.equipment"].create(values)

    def _make_visit(self, job, **vals):
        # Test env user is the inactive __system__ superuser (id 1),
        # which browse() filters out of many2many writes; use the
        # active admin user as technician instead.
        technician = self.env.user
        if not technician.active:
            technician = self.env.ref("base.user_admin")
        values = {
            "job_id": job.id,
            "date": self._days_ago(4),
            "motif": "assessment",
            "technician_ids": [Command.set([technician.id])],
            "duration_hours": 1.5,
        }
        values.update(vals)
        return self.env["restoration.visit"].create(values)

    def _make_placement(self, job, equipment, **vals):
        values = {
            "job_id": job.id,
            "equipment_id": equipment.id,
            "installed_date": self._days_ago(4),
            "installed_by_id": self.env.user.id,
            "reading_interval_hours": 48,
        }
        values.update(vals)
        return self.env["restoration.placement"].create(values)

    def _make_reading(self, placement, **vals):
        values = {
            "placement_id": placement.id,
            "date": self._days_ago(3),
            "humidity": 55.0,
            "action_taken": "none",
            "user_id": self.env.user.id,
        }
        values.update(vals)
        return self.env["restoration.reading"].create(values)

    def _make_line(self, job, **vals):
        values = {
            "job_id": job.id,
            "name": "Ligne AT",
            "quantity": 1.0,
            "unit_price": 10.0,
            "approval_state": "pending",
        }
        values.update(vals)
        return self.env["restoration.job.line"].create(values)

    def _as(self, user, model_name, record):
        return self.env(user=user)[model_name].browse(record.id)

    def _activity_count(self, res_model, res_id, summary):
        return self.env["mail.activity"].search_count([
            ("res_model", "=", res_model),
            ("res_id", "=", res_id),
            ("summary", "=", summary),
        ])

    def _assert_duplicate_rejected(self, func):
        try:
            with self.cr.savepoint():
                func()
                self.env.flush_all()
        except (IntegrityError, ValidationError):
            return
        self.fail("Duplicate creation should have been rejected.")

    def _age_job(self, job, days):
        # Test-only backdating (house pattern): creates an old record
        # for the cron threshold without touching module code.
        self.env.cr.execute(
            "UPDATE restoration_job SET create_date = %s WHERE id = %s",
            (self._days_ago(days), job.id))
        job.invalidate_recordset(["create_date"])

    # ------------------------------------------------------------------
    # AT-01 / AT-02
    # ------------------------------------------------------------------
    def test_at01_flag_searches_do_not_raise(self):
        job = self._make_job(urgency="emergency", user_id=False)
        urgent_ids = self.env["restoration.job"].search([
            ("is_unassigned_urgent", "=", True)]).ids
        self.assertIn(job.id, urgent_ids)
        overdue = self.env["restoration.placement"].search([
            ("reading_overdue", "=", True)])
        self.assertIsNotNone(overdue)

    def test_at02_uninstall_reinstall_pipeline(self):
        self.skipTest(
            "AT-02 is verified by the pipeline (uninstall/reinstall), "
            "not by a TransactionCase.")

    # ------------------------------------------------------------------
    # AT-03
    # ------------------------------------------------------------------
    def test_at03_job_sequence_and_duplicate_name(self):
        first = self._make_job()
        second = self._make_job()
        self.assertTrue(first.name.startswith("DRM/"), first.name)
        self.assertTrue(second.name.startswith("DRM/"), second.name)
        self.assertGreater(
            int(second.name.split("/")[-1]), int(first.name.split("/")[-1]))
        explicit = self._make_job(name="DRM/TEST-AT03")
        self.assertEqual(explicit.name, "DRM/TEST-AT03")
        self._assert_duplicate_rejected(
            lambda: self._make_job(name="DRM/TEST-AT03"))

    # ------------------------------------------------------------------
    # AT-04
    # ------------------------------------------------------------------
    def test_at04_stage_gates(self):
        job = self._make_job(user_id=False)
        with self.assertRaises(UserError):
            job.action_start_assessment()
        with self.assertRaises(UserError):
            job.action_start_work()
        with self.assertRaises(UserError):
            job.action_close_job()
        job.action_assign_to_me()
        self.assertEqual(job.user_id, self.env.user)
        job.action_start_assessment()
        self.assertEqual(job.stage, "assessment")
        with self.assertRaises(UserError):
            job.action_start_work()
        self._make_visit(job)
        job.action_start_work()
        self.assertEqual(job.stage, "in_progress")
        with self.assertRaises(UserError):
            job.action_start_drying()
        self.assertEqual(job.stage, "in_progress")
        with self.assertRaises(ValidationError):
            job.write({"stage": "closed"})
        self.assertEqual(job.stage, "in_progress")

    # ------------------------------------------------------------------
    # AT-05
    # ------------------------------------------------------------------
    def test_at05_visit_constraints(self):
        job = self._make_job()
        with self.assertRaises(ValidationError):
            self.env["restoration.visit"].create({
                "job_id": job.id,
                "date": self._days_ago(4),
                "technician_ids": [Command.clear()],
            })
        with self.assertRaises(ValidationError):
            self._make_visit(job, date=self._days_ago(6))
        visit = self._make_visit(job)
        self.assertEqual(visit.job_id, job)
        self.assertTrue(visit.name.startswith("VIS/"), visit.name)

    # ------------------------------------------------------------------
    # AT-06
    # ------------------------------------------------------------------
    def test_at06_serial_unique_per_company(self):
        company_b = self._make_company("Restoration Company B AT06")
        first = self._make_equipment("AT06-SER-001")
        other = self._make_equipment(
            "AT06-SER-001", company_id=company_b.id)
        self.assertEqual(other.company_id, company_b)
        spaced = self._make_equipment("  AT06-SPACE  ")
        self.assertEqual(spaced.serial_number, "AT06-SPACE")
        self._assert_duplicate_rejected(
            lambda: self._make_equipment("AT06-SER-001"))
        self.assertTrue(first.id)

    # ------------------------------------------------------------------
    # AT-07 / AT-08 / AT-09 / AT-10
    # ------------------------------------------------------------------
    def test_at07_one_active_placement_per_equipment(self):
        job = self._make_job()
        equipment = self._make_equipment("AT07-EQ-001")
        first = self._make_placement(job, equipment)
        with self.assertRaises(ValidationError):
            self._make_placement(job, equipment)
        first.action_retrieve()
        second = self._make_placement(job, equipment)
        self.assertEqual(second.equipment_id, equipment)

    def test_at08_equipment_state_sync(self):
        job = self._make_job()
        equipment = self._make_equipment("AT08-EQ-001")
        placement = self._make_placement(job, equipment)
        equipment.invalidate_recordset()
        self.assertEqual(equipment.state, "deployed")
        self.assertEqual(equipment.current_placement_id, placement)
        self.assertEqual(equipment.current_job_id, job)
        self.assertFalse(equipment.is_available)
        placement.action_retrieve()
        equipment.invalidate_recordset()
        self.assertEqual(equipment.state, "in_stock")
        self.assertFalse(equipment.current_placement_id)
        self.assertFalse(equipment.current_job_id)
        self.assertTrue(equipment.is_available)

    def test_at09_placement_guards(self):
        job = self._make_job()
        maintenance = self._make_equipment(
            "AT09-EQ-MAINT", state="in_maintenance")
        with self.assertRaises(ValidationError):
            self._make_placement(job, maintenance)
        retired = self._make_equipment("AT09-EQ-RET", state="retired")
        with self.assertRaises(ValidationError):
            self._make_placement(job, retired)
        company_b = self._make_company("Restoration Company B AT09")
        foreign = self._make_equipment(
            "AT09-EQ-FOREIGN", company_id=company_b.id)
        with self.assertRaises(ValidationError):
            self._make_placement(job, foreign)
        available = self._make_equipment("AT09-EQ-OK")
        with self.assertRaises(ValidationError):
            self._make_placement(
                job, available, reading_interval_hours=0)
        with self.assertRaises(ValidationError):
            self._make_placement(
                job, available, reading_interval_hours=721)

    def test_at10_retrieval(self):
        job = self._make_job()
        equipment = self._make_equipment("AT10-EQ-001")
        placement = self._make_placement(job, equipment)
        placement.action_retrieve()
        self.assertEqual(placement.state, "retrieved")
        self.assertTrue(placement.pickup_date)
        self.assertGreaterEqual(placement.pickup_date, placement.installed_date)
        self.assertEqual(placement.retrieved_by_id, self.env.user)
        self.assertGreater(placement.duration_hours, 0)
        with self.assertRaises(UserError):
            placement.action_retrieve()
        with self.assertRaises(ValidationError):
            placement.write({
                "pickup_date": placement.installed_date - timedelta(days=1)})
        other = self._make_equipment("AT10-EQ-002")
        with self.assertRaises(ValidationError):
            self._make_placement(job, other, state="retrieved")

    # ------------------------------------------------------------------
    # AT-11 / AT-12 / AT-13
    # ------------------------------------------------------------------
    def test_at11_reading_bounds_and_latest(self):
        job = self._make_job()
        equipment = self._make_equipment("AT11-EQ-001")
        placement = self._make_placement(job, equipment)
        with self.assertRaises(ValidationError):
            self._make_reading(placement, humidity=-1.0)
        with self.assertRaises(ValidationError):
            self._make_reading(placement, humidity=101.0)
        with self.assertRaises(ValidationError):
            self._make_reading(
                placement, date=placement.installed_date - timedelta(hours=1))
        moment = self._days_ago(2)
        self._make_reading(placement, date=moment, humidity=10.0)
        self._make_reading(placement, date=moment, humidity=20.0)
        self._make_reading(
            placement, date=moment - timedelta(days=1), humidity=99.0)
        placement.invalidate_recordset()
        self.assertEqual(placement.last_reading_value, 20.0)
        self.assertEqual(placement.last_reading_date, moment)
        self.assertEqual(placement.reading_count, 3)
        placement.action_retrieve()
        with self.assertRaises(ValidationError):
            self._make_reading(
                placement, date=placement.pickup_date + timedelta(days=1))

    def test_at12_job_amounts(self):
        job = self._make_job()
        self._make_line(job, name="Pending", quantity=2.0, unit_price=5.0)
        self._make_line(
            job, name="To invoice", quantity=3.0, unit_price=10.0,
            approval_state="approved")
        self._make_line(
            job, name="Approved free", quantity=1.0, unit_price=20.0,
            approval_state="approved")
        job.action_create_invoice()
        job.invalidate_recordset()
        self.assertEqual(job.amount_pending, 10.0)
        self.assertEqual(job.amount_approved, 50.0)
        # Both approved lines are invoiced together (see AT-16).
        self.assertEqual(job.amount_invoiced, 50.0)
        self.assertEqual(job.amount_total, 60.0)
        self.assertEqual(job.amount_to_invoice, 0.0)

    def test_at13_reading_overdue_interval(self):
        job = self._make_job()
        eq_slow = self._make_equipment("AT13-EQ-48")
        eq_fast = self._make_equipment("AT13-EQ-24")
        eq_recent = self._make_equipment("AT13-EQ-RECENT")
        installed = self._now() - timedelta(hours=36)
        slow = self._make_placement(
            job, eq_slow, installed_date=installed, reading_interval_hours=48)
        fast = self._make_placement(
            job, eq_fast, installed_date=installed, reading_interval_hours=24)
        recent = self._make_placement(
            job, eq_recent, installed_date=self._days_ago(10),
            reading_interval_hours=48)
        self._make_reading(recent, date=self._now() - timedelta(hours=1))
        self.assertFalse(slow.reading_overdue)
        self.assertTrue(fast.reading_overdue)
        self.assertFalse(recent.reading_overdue)
        overdue_ids = self.env["restoration.placement"].search([
            ("reading_overdue", "=", True)]).ids
        self.assertIn(fast.id, overdue_ids)
        self.assertNotIn(slow.id, overdue_ids)

    # ------------------------------------------------------------------
    # AT-14 / AT-15 / AT-16 / AT-17
    # ------------------------------------------------------------------
    def test_at14_approval_manager_only(self):
        job = self._make_job()
        line = self._make_line(job)
        plain_line = self._as(
            self.plain_user, "restoration.job.line", line)
        with self.assertRaises(AccessError):
            plain_line.action_approve()
        with self.assertRaises(AccessError):
            plain_line.write({"approval_state": "approved"})
        manager_line = self._as(
            self.manager_user, "restoration.job.line", line)
        manager_line.action_approve()
        line.invalidate_recordset()
        self.assertEqual(line.approval_state, "approved")
        self.assertEqual(line.approved_by_id, self.manager_user)
        self.assertTrue(line.approved_date)
        self.assertFalse(line.rejection_reason)

        line2 = self._make_line(job, name="To reject")
        manager_line2 = self._as(
            self.manager_user, "restoration.job.line", line2)
        with self.assertRaises(UserError):
            manager_line2.action_reject()
        manager_line2.write({"rejection_reason": "Prix non conforme"})
        manager_line2.action_reject()
        line2.invalidate_recordset()
        self.assertEqual(line2.approval_state, "rejected")
        self.assertFalse(line2.approved_by_id)
        self.assertFalse(line2.approved_date)

    def test_at15_invoiced_line_immutable(self):
        job = self._make_job()
        line = self._make_line(
            job, quantity=1.0, unit_price=30.0, approval_state="approved")
        job.action_create_invoice()
        self.assertTrue(line.invoice_id)
        attempts = [
            {"quantity": 9.0},
            {"unit_price": 9.0},
            {"name": "Changed"},
            {"product_id": self.service_product.id},
            {"approval_state": "pending"},
        ]
        for vals in attempts:
            with self.assertRaises(ValidationError):
                line.write(vals)
        with self.assertRaises(UserError):
            line.unlink()

    def test_at16_invoice_content(self):
        job = self._make_job(payer_partner_id=self.payer.id)
        approved_product = self._make_line(
            job, name="Approved product", quantity=2.0, unit_price=10.0,
            product_id=self.service_product.id, approval_state="approved")
        approved_free = self._make_line(
            job, name="Approved free text", quantity=1.0, unit_price=15.0,
            approval_state="approved")
        pending = self._make_line(job, name="Pending line")
        rejected = self._make_line(
            job, name="Rejected line", approval_state="rejected",
            rejection_reason="Non conforme")
        result = job.action_create_invoice()
        move = self.env["account.move"].browse(result["res_id"])
        self.assertEqual(move.state, "draft")
        self.assertEqual(move.move_type, "out_invoice")
        self.assertEqual(move.partner_id, self.payer)
        self.assertEqual(move.company_id, self.company)
        self.assertEqual(len(move.invoice_line_ids), 2)
        self.assertEqual(move.amount_untaxed, 35.0)
        for line in (approved_product, approved_free):
            self.assertEqual(line.invoice_id, move)
        self.assertFalse(pending.invoice_id)
        self.assertFalse(rejected.invoice_id)
        self.assertEqual(job.invoice_id, move)

    def test_at17_invoice_idempotence(self):
        job = self._make_job()
        line = self._make_line(
            job, quantity=1.0, unit_price=12.0, approval_state="approved")
        before = self.env["account.move"].search_count([
            ("invoice_origin", "=", job.name)])
        job.action_create_invoice()
        second = job.action_create_invoice()
        after = self.env["account.move"].search_count([
            ("invoice_origin", "=", job.name)])
        self.assertEqual(after, before + 1)
        self.assertEqual(second.get("tag"), "display_notification")
        self.assertTrue(line.invoice_id)

        empty_job = self._make_job()
        self._make_line(empty_job)
        empty_before = self.env["account.move"].search_count([
            ("invoice_origin", "=", empty_job.name)])
        result = empty_job.action_create_invoice()
        empty_after = self.env["account.move"].search_count([
            ("invoice_origin", "=", empty_job.name)])
        self.assertEqual(result.get("tag"), "display_notification")
        self.assertEqual(empty_after, empty_before)

    # ------------------------------------------------------------------
    # AT-18 / AT-19
    # ------------------------------------------------------------------
    def test_at18_close_blocked_by_active_placement(self):
        job = self._make_job(user_id=self.env.user.id, stage="drying")
        equipment = self._make_equipment("AT18-EQ-001")
        self._make_placement(job, equipment)
        with self.assertRaises(UserError):
            job.action_go_to_report()
        self.assertEqual(job.stage, "drying")

        report_job = self._make_job(
            stage="report", report_generated=True)
        equipment2 = self._make_equipment("AT18-EQ-002")
        self._make_placement(report_job, equipment2)
        self._make_line(report_job, approval_state="approved")
        with self.assertRaises(UserError):
            report_job.action_close_job()
        self.assertEqual(report_job.stage, "report")

    def test_at19_full_close_and_reopen(self):
        job = self._make_job(user_id=False)
        job.action_assign_to_me()
        job.action_start_assessment()
        self._make_visit(job)
        job.action_start_work()
        equipment = self._make_equipment("AT19-EQ-001")
        placement = self._make_placement(
            job, equipment, installed_date=self._days_ago(2))
        self._make_reading(placement, date=self._days_ago(1), humidity=45.0)
        job.action_start_drying()
        self._make_line(job, approval_state="approved")
        placement.action_retrieve()
        job.action_go_to_report()
        job.action_mark_report_generated()
        job.action_close_job()
        self.assertEqual(job.stage, "closed")
        self.assertTrue(job.closed_date)
        plain_job = self._as(self.plain_user, "restoration.job", job)
        with self.assertRaises(AccessError):
            plain_job.action_reopen_job()
        manager_job = self._as(self.manager_user, "restoration.job", job)
        manager_job.action_reopen_job()
        job.invalidate_recordset()
        self.assertEqual(job.stage, "report")
        self.assertFalse(job.report_generated)
        self.assertFalse(job.closed_date)

    # ------------------------------------------------------------------
    # AT-20 / AT-21 (crons)
    # ------------------------------------------------------------------
    def test_at20_cron_unassigned_urgent(self):
        target = self._make_job(urgency="emergency", user_id=False)
        assigned = self._make_job(
            urgency="emergency", user_id=self.env.user.id)
        normal = self._make_job(urgency="normal", user_id=False)
        recent = self._make_job(urgency="high", user_id=False)
        closed = self._make_job(
            urgency="emergency", user_id=False, stage="closed")
        for old_job in (target, assigned, normal, closed):
            self._age_job(old_job, 2)
        self.env["restoration.job"].cron_alert_unassigned_urgent_jobs()
        self.assertEqual(self._activity_count(
            "restoration.job", target.id, "Urgence non assignée"), 1)
        for other in (assigned, normal, recent, closed):
            self.assertEqual(self._activity_count(
                "restoration.job", other.id, "Urgence non assignée"), 0)
        self.env["restoration.job"].cron_alert_unassigned_urgent_jobs()
        self.assertEqual(self._activity_count(
            "restoration.job", target.id, "Urgence non assignée"), 1)

    def test_at21_cron_reading_overdue(self):
        job = self._make_job(user_id=self.env.user.id)
        eq_overdue = self._make_equipment("AT21-EQ-OVER")
        overdue = self._make_placement(job, eq_overdue)
        self._make_reading(overdue, date=self._days_ago(3), humidity=60.0)
        eq_recent = self._make_equipment("AT21-EQ-RECENT")
        recent = self._make_placement(job, eq_recent)
        self._make_reading(
            recent, date=self._now() - timedelta(hours=2), humidity=40.0)
        eq_done = self._make_equipment("AT21-EQ-DONE")
        retrieved = self._make_placement(job, eq_done)
        retrieved.action_retrieve()
        self.env[
            "restoration.placement"
        ].cron_alert_reading_overdue_placements()
        self.assertEqual(self._activity_count(
            "restoration.placement", overdue.id, "Relevé manquant"), 1)
        self.assertEqual(self._activity_count(
            "restoration.placement", recent.id, "Relevé manquant"), 0)
        self.assertEqual(self._activity_count(
            "restoration.placement", retrieved.id, "Relevé manquant"), 0)
        self.env[
            "restoration.placement"
        ].cron_alert_reading_overdue_placements()
        self.assertEqual(self._activity_count(
            "restoration.placement", overdue.id, "Relevé manquant"), 1)

    # ------------------------------------------------------------------
    # AT-22 (dashboard)
    # ------------------------------------------------------------------
    def test_at22_dashboard_exact_keys_and_values(self):
        self._make_job(urgency="emergency", user_id=False)
        job = self._make_job()
        equipment = self._make_equipment("AT22-EQ-001")
        self._make_placement(
            job, equipment, installed_date=self._days_ago(4),
            reading_interval_hours=24)
        billable = self._make_job()
        self._make_line(
            billable, quantity=2.0, unit_price=30.0,
            approval_state="approved")
        self._make_job(stage="report")
        company = self.company
        data = self.env["restoration.job"].get_dashboard_data()
        self.assertEqual(set(data), {
            "unassigned_urgent_count",
            "reading_overdue_count",
            "deployed_equipment_count",
            "approved_unbilled_amount",
            "currency_code",
            "approved_unbilled_job_count",
            "awaiting_report_count",
        })
        self.assertEqual(data["unassigned_urgent_count"],
                         self.env["restoration.job"].search_count([
                             ("company_id", "=", company.id),
                             ("is_unassigned_urgent", "=", True)]))
        self.assertEqual(data["reading_overdue_count"],
                         self.env["restoration.placement"].search_count([
                             ("company_id", "=", company.id),
                             ("reading_overdue", "=", True)]))
        self.assertEqual(data["deployed_equipment_count"],
                         self.env["restoration.equipment"].search_count([
                             ("company_id", "=", company.id),
                             ("state", "=", "deployed")]))
        self.assertEqual(data["awaiting_report_count"],
                         self.env["restoration.job"].search_count([
                             ("company_id", "=", company.id),
                             ("stage", "=", "report")]))
        billable_jobs = self.env["restoration.job"].search([
            ("company_id", "=", company.id), ("amount_to_invoice", ">", 0)])
        self.assertEqual(data["approved_unbilled_job_count"], len(billable_jobs))
        self.assertEqual(
            data["approved_unbilled_amount"],
            round(sum(billable_jobs.mapped("amount_to_invoice")), 2))
        self.assertEqual(data["currency_code"], company.currency_id.name)
        self.assertGreaterEqual(data["unassigned_urgent_count"], 1)
        self.assertGreaterEqual(data["approved_unbilled_amount"], 60.0)

    # ------------------------------------------------------------------
    # AT-23 (report render, frontend-owned template)
    # ------------------------------------------------------------------
    def test_at23_report_renders(self):
        client = self._make_partner("AT23 Client Unique")
        payer = self._make_partner("AT23 Payeur Unique")
        job = self._make_job(
            partner_id=client.id, payer_partner_id=payer.id,
            site_name="AT23 Site Unique", stage="drying",
            user_id=self.env.user.id)
        self._make_visit(job, notes="AT23 visite note unique")
        equipment = self._make_equipment("AT23-EQ-001")
        placement = self._make_reading(
            self._make_placement(job, equipment), humidity=33.0)
        self.assertTrue(placement)
        self._make_line(
            job, name="AT23 approved service unique", quantity=1.0,
            unit_price=42.0, approval_state="approved")
        report = self.env["ir.actions.report"].search([
            ("model", "=", "restoration.job"),
            ("report_name", "ilike", "restoration"),
        ], limit=1)
        if not report:
            self.skipTest("Restoration report not provided by frontend agent")
        html = self.env["ir.actions.report"]._render_qweb_html(
            report.id, [job.id])[0]
        if isinstance(html, bytes):
            html = html.decode("utf-8", errors="ignore")
        self.assertIn("AT23 Client Unique", html)
        self.assertIn("AT23 Payeur Unique", html)
        self.assertIn("AT23 Site Unique", html)
        self.assertIn("AT23 visite note unique", html)
        self.assertIn("AT23-EQ-001", html)
        self.assertIn("AT23 approved service unique", html)
        self.assertTrue("Client" in html and (
            "Technicien" in html or "Technician" in html))

    # ------------------------------------------------------------------
    # AT-24 / AT-25 / AT-26
    # ------------------------------------------------------------------
    def test_at24_multi_company_rules(self):
        job = self._make_job()
        equipment = self._make_equipment("AT24-EQ-001")
        placement = self._make_placement(job, equipment)
        reading = self._make_reading(placement)
        visit = self._make_visit(job)
        line = self._make_line(job)
        company_b = self._make_company("Restoration Company B AT24")
        user_b = self._make_user(
            "at24_company_b",
            [self.env.ref("damage_restoration_manager.group_restoration_user")],
            company=company_b)
        env_b = self.env(user=user_b)
        checks = [
            ("restoration.job", job),
            ("restoration.visit", visit),
            ("restoration.equipment", equipment),
            ("restoration.placement", placement),
            ("restoration.reading", reading),
            ("restoration.job.line", line),
        ]
        for model_name, record in checks:
            visible = env_b[model_name].search([("id", "=", record.id)])
            self.assertFalse(visible, model_name)
            self.assertNotIn(record.id, env_b[model_name].search([]).ids)

    def test_at25_basic_access_rights(self):
        env_plain = self.env(user=self.plain_user)
        job = env_plain["restoration.job"].create({
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "incident_type": "water",
            "incident_date": self._days_ago(5),
        })
        visit = env_plain["restoration.visit"].create({
            "job_id": job.id,
            "date": self._days_ago(4),
            "technician_ids": [Command.set([self.plain_user.id])],
        })
        self.assertTrue(visit.id)
        equipment = self._make_equipment("AT25-EQ-001")
        placement = env_plain["restoration.placement"].create({
            "job_id": job.id,
            "equipment_id": equipment.id,
            "installed_date": self._days_ago(1),
            "installed_by_id": self.plain_user.id,
        })
        self.assertTrue(placement.id)
        equipment.invalidate_recordset()
        self.assertEqual(equipment.state, "deployed")
        reading = env_plain["restoration.reading"].create({
            "placement_id": placement.id,
            "date": self._now() - timedelta(hours=2),
            "humidity": 50.0,
            "user_id": self.plain_user.id,
        })
        self.assertTrue(reading.id)
        line = env_plain["restoration.job.line"].create({
            "job_id": job.id,
            "name": "Plain line",
            "quantity": 1.0,
            "unit_price": 5.0,
        })
        self.assertTrue(line.id)
        with self.assertRaises(AccessError):
            env_plain["restoration.equipment"].create({
                "name": "Forbidden fleet",
                "serial_number": "AT25-FORBIDDEN",
                "company_id": self.company.id,
            })
        plain_equipment = env_plain["restoration.equipment"].browse(equipment.id)
        with self.assertRaises(AccessError):
            plain_equipment.write({"depot": "Autre dépôt"})
        deletable_job = env_plain["restoration.job"].create({
            "partner_id": self.partner.id,
            "incident_type": "fire",
            "incident_date": self._now(),
        })
        with self.assertRaises(AccessError):
            env_plain["restoration.job"].browse(deletable_job.id).unlink()
        env_manager = self.env(user=self.manager_user)
        managed = env_manager["restoration.equipment"].create({
            "name": "Manager fleet",
            "serial_number": "AT25-MGR-001",
            "company_id": self.company.id,
        })
        managed.write({"depot": "Dépôt manager"})
        self.assertTrue(managed.unlink())

    def test_at26_native_attachment(self):
        job = self._make_job()
        visit = self._make_visit(job)
        attachment_values = {
            "name": "photo-visite.txt",
            "res_model": "restoration.visit",
            "res_id": visit.id,
            "mimetype": "text/plain",
        }
        # Odoo 20 removed the base64 'datas' field in favour of
        # binary 'raw'; older versions only accept 'datas'.
        if "raw" in self.env["ir.attachment"]._fields:
            attachment_values["raw"] = b"hello"
        else:
            attachment_values["datas"] = "aGVsbG8="
        attachment = self.env["ir.attachment"].create(
            attachment_values)
        self.assertEqual(attachment.res_id, visit.id)
        linked = self.env["ir.attachment"].search([
            ("res_model", "=", "restoration.visit"),
            ("res_id", "=", visit.id)])
        self.assertIn(attachment.id, linked.ids)
        binary_fields = [
            name for name, field in visit._fields.items()
            if field.type == "binary"
        ]
        self.assertFalse(binary_fields)

    # ------------------------------------------------------------------
    # AT-27 (demo data, when loaded)
    # ------------------------------------------------------------------
    def test_at27_demo_data_when_loaded(self):
        refs = {
            "job_water": "restoration_job_water_demo",
            "job_fire": "restoration_job_fire_demo",
        }
        records = {
            key: self.env.ref(
                "damage_restoration_manager.%s" % xmlid,
                raise_if_not_found=False)
            for key, xmlid in refs.items()
        }
        equipments = [
            self.env.ref(
                "damage_restoration_manager.%s" % xmlid,
                raise_if_not_found=False)
            for xmlid in (
                "equipment_restoration_dehumidifier_demo",
                "equipment_restoration_fan_demo",
                "equipment_restoration_scrubber_demo")
        ]
        if not all(records.values()) or not all(equipments):
            self.skipTest("Demo data not loaded in this database")
        self.assertEqual(len(self.env["restoration.equipment"].browse(
            [eq.id for eq in equipments])), 3)
        for job in records.values():
            self.assertTrue(job.name.startswith("DRM/"), job.name)
        water = records["job_water"]
        self.assertEqual(water.stage, "drying")
        active = water.placement_ids.filtered(
            lambda placement: placement.state == "active")
        self.assertEqual(len(active), 1)
        self.assertTrue(active[0].reading_overdue)
        self.assertTrue(water.line_ids.filtered(
            lambda line: line.approval_state == "approved"
            and not line.invoice_id))
        self.assertTrue(water.line_ids.filtered(
            lambda line: line.approval_state == "pending"))
        fire = records["job_fire"]
        self.assertEqual(fire.stage, "closed")
        self.assertTrue(fire.report_generated)
        self.assertTrue(fire.closed_date)
        self.assertTrue(fire.line_ids.filtered(
            lambda line: line.approval_state == "approved" and line.invoice_id))

    # ------------------------------------------------------------------
    # AT-28 / AT-29 / AT-30
    # ------------------------------------------------------------------
    def test_at28_protected_deletions(self):
        deletable = self._make_job()
        self.assertTrue(deletable.unlink())
        with_children = self._make_job()
        self._make_visit(with_children)
        with self.assertRaises(UserError):
            with_children.unlink()
        job = self._make_job()
        equipment = self._make_equipment("AT28-EQ-001")
        placement = self._make_placement(job, equipment)
        with self.assertRaises(UserError):
            placement.unlink()
        self._make_reading(placement)
        placement.action_retrieve()
        with self.assertRaises(UserError):
            placement.unlink()
        with self.assertRaises(UserError):
            equipment.unlink()
        advanced = self._make_job(stage="assessment")
        with self.assertRaises(UserError):
            advanced.unlink()

    def test_at29_flag_searches_complement(self):
        urgent = self._make_job(urgency="high", user_id=False)
        assigned = self._make_job(
            urgency="emergency", user_id=self.env.user.id)
        low = self._make_job(urgency="low", user_id=False)
        jobs_true = self.env["restoration.job"].search([
            ("is_unassigned_urgent", "=", True)]).ids
        jobs_false = self.env["restoration.job"].search([
            ("is_unassigned_urgent", "=", False)]).ids
        self.assertIn(urgent.id, jobs_true)
        self.assertNotIn(urgent.id, jobs_false)
        self.assertIn(assigned.id, jobs_false)
        self.assertNotIn(assigned.id, jobs_true)
        self.assertIn(low.id, jobs_false)

        job = self._make_job()
        eq_over = self._make_equipment("AT29-EQ-OVER")
        eq_ok = self._make_equipment("AT29-EQ-OK")
        overdue = self._make_placement(
            job, eq_over, installed_date=self._days_ago(4),
            reading_interval_hours=24)
        recent = self._make_placement(
            job, eq_ok, installed_date=self._now() - timedelta(hours=3),
            reading_interval_hours=48)
        placements_true = self.env["restoration.placement"].search([
            ("reading_overdue", "=", True)]).ids
        placements_false = self.env["restoration.placement"].search([
            ("reading_overdue", "=", False)]).ids
        self.assertIn(overdue.id, placements_true)
        self.assertNotIn(overdue.id, placements_false)
        self.assertIn(recent.id, placements_false)
        self.assertNotIn(recent.id, placements_true)

    def test_at30_static_source_controls(self):
        module_path = Path(__file__).resolve().parents[1]
        # Fragments are assembled so this test file does not match
        # its own forbidden-pattern search.
        forbidden_params = ["get" + "_param", "set" + "_param"]
        python_files = (
            list(module_path.glob("*.py"))
            + list((module_path / "models").glob("*.py")))
        for path in python_files:
            content = path.read_text(encoding="utf-8")
            for forbidden in forbidden_params:
                self.assertNotIn(forbidden, content, str(path))
            start = 0
            marker = "Command" + ".set("
            while True:
                index = content.find(marker, start)
                if index < 0:
                    break
                self.assertEqual(
                    content[index - 1], "[",
                    "Command.set must be wrapped in a list: %s" % path)
                start = index + len(marker)
        for folder_name in ("views", "report"):
            folder = module_path / folder_name
            if not folder.exists():
                continue
            for path in folder.glob("*.xml"):
                content = path.read_text(encoding="utf-8")
                self.assertNotIn("<" + "tree", content, str(path))
                self.assertNotIn("&" + "nbsp;", content, str(path))
        demo_path = module_path / "demo" / "demo.xml"
        if demo_path.exists():
            demo_content = demo_path.read_text(encoding="utf-8")
            self.assertNotIn("datetime" + ".date.today()", demo_content)
            self.assertNotIn("datetime" + ".timedelta", demo_content)
            self.assertNotIn("datetime" + ".datetime.combine", demo_content)
        static_src = module_path / "static" / "src"
        if static_src.exists():
            for path in static_src.rglob("*"):
                if path.is_file():
                    content = path.read_text(encoding="utf-8", errors="ignore")
                    self.assertNotIn("&" + "nbsp;", content, str(path))

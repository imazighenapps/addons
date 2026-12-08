# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDocumentShreddingManager(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env["shred.collection"])
        cls.partner = cls.env["res.partner"].create({
            "name": "Shredding Test Law Firm",
            "email": "test@shredding.example.com",
        })
        cls.journal = cls.env["account.journal"].search([
            ("type", "=", "sale"),
            ("company_id", "=", cls.env.company.id),
        ], limit=1)
        if not cls.journal:
            cls.journal = cls.env["account.journal"].create({
                "name": "Shredding Test Sales",
                "type": "sale",
                "code": "TSHRD",
                "company_id": cls.env.company.id,
            })

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _partner(self, name):
        return self.env["res.partner"].create({"name": name})

    def _site(self, partner=None, name="Test Site", **values):
        vals = {
            "name": name,
            "partner_id": (partner or self.partner).id,
            "frequency": "weekly",
            "weekday": self.today.weekday(),
            "seal_required": True,
        }
        vals.update(values)
        return self.env["shred.service.point"].create(vals)

    def _container(self, code, site=None, **values):
        vals = {
            "code": code,
            "container_type": "console",
            "status": "at_customer",
        }
        if site:
            vals["service_point_id"] = site.id
        vals.update(values)
        return self.env["shred.container"].create(vals)

    def _contract(self, partner=None, state="active", lines=None, **values):
        vals = {
            "partner_id": (partner or self.partner).id,
            "date_start": self.today - timedelta(days=60),
            "date_end": self.today + timedelta(days=300),
            "state": state,
        }
        if lines:
            vals["line_ids"] = [
                fields.Command.create(line) for line in lines]
        vals.update(values)
        return self.env["shred.contract"].create(vals)

    def _default_lines(self):
        return [{
            "container_type": "console",
            "quantity": 2,
            "rental_price_monthly": 50.0,
            "collection_price": 10.0,
        }]

    def _collection(self, site, contract=None, scheduled=None,
                    status="planned", lines=None):
        vals = {
            "service_point_id": site.id,
            "scheduled_date": scheduled or self.today,
            "status": status,
        }
        if contract:
            vals["contract_id"] = contract.id
        if lines:
            vals["line_ids"] = [
                fields.Command.create(line) for line in lines]
        return self.env["shred.collection"].create(vals)

    def _prev_month(self):
        first_of_month = self.today.replace(day=1)
        prev_end = first_of_month - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        return prev_start, prev_end

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------
    def test_01_defaults_and_sequences(self):
        site = self._site()
        self.assertTrue(site.seal_required)
        self.assertEqual(site.frequency, "weekly")
        container = self._container("TST-DEF-001", site)
        self.assertEqual(container.status, "at_customer")
        contract = self._contract(state="draft")
        self.assertEqual(contract.state, "draft")
        self.assertTrue(contract.name.startswith("SHRED/"))
        batch = self.env["shred.destruction.batch"].create({
            "method": "Test shredding",
        })
        self.assertTrue(batch.name.startswith("DEST/"))
        route = self.env["shred.route"].create({})
        self.assertTrue(route.name.startswith("ROUTE/"))
        self.assertEqual(route.date, self.today)

    def test_02_contract_dates_and_transitions(self):
        contract = self._contract(state="draft")
        contract.action_activate()
        self.assertEqual(contract.state, "active")
        with self.assertRaises(UserError):
            contract.action_activate()
        contract.action_cancel()
        self.assertEqual(contract.state, "cancelled")
        with self.assertRaises(ValidationError):
            self._contract(
                date_start=self.today, date_end=self.today - timedelta(days=1))

    def test_03_container_site_mismatch_refused(self):
        site_a = self._site(name="Site A")
        site_b = self._site(name="Site B")
        foreign = self._container("TST-FOREIGN-001", site_b)
        with self.assertRaises(ValidationError):
            self._collection(site_a, lines=[{
                "container_id": foreign.id,
                "seal_out": "SEAL-X",
            }])

    def test_04_seal_required_at_collect(self):
        site = self._site(seal_required=True)
        container = self._container("TST-SEAL-001", site)
        collection = self._collection(site, lines=[{
            "container_id": container.id,
        }])
        with self.assertRaises(ValidationError):
            collection.action_collect()
        self.assertEqual(collection.status, "planned")

    def test_05_collect_and_receive_flow(self):
        site = self._site()
        container = self._container("TST-FLOW-001", site)
        collection = self._collection(site, lines=[{
            "container_id": container.id,
            "seal_out": "SEAL-OUT-1",
            "bags_count": 2,
            "weight_kg": 12.5,
        }])
        collection.action_collect()
        self.assertEqual(collection.status, "collected")
        self.assertTrue(collection.name.startswith("COLL/"))
        self.assertEqual(container.status, "in_transit")
        self.assertEqual(container.current_seal_no, "SEAL-OUT-1")
        collection.action_receive()
        self.assertEqual(collection.status, "received")
        self.assertEqual(container.status, "at_depot")

    def test_06_invalid_collection_transitions(self):
        site = self._site()
        collection = self._collection(site)
        with self.assertRaises(UserError):
            collection.action_receive()

    def test_07_full_flow_one_certificate_per_client(self):
        partner_b = self._partner("Second Client")
        site_a = self._site(name="Flow Site A")
        site_b = self._site(partner=partner_b, name="Flow Site B")
        container_a = self._container("TST-BATCH-A", site_a)
        container_b = self._container("TST-BATCH-B", site_b)
        collection_a = self._collection(site_a, status="received", lines=[{
            "container_id": container_a.id,
            "seal_out": "SEAL-A", "seal_in": "SEAL-A",
        }])
        collection_b = self._collection(site_b, status="received", lines=[{
            "container_id": container_b.id,
            "seal_out": "SEAL-B", "seal_in": "SEAL-B",
        }])
        batch = self.env["shred.destruction.batch"].create({
            "method": "Cross-cut shredding on site",
            "collection_ids": [fields.Command.set((collection_a + collection_b).ids)],
        })
        batch.action_generate_certificates()
        certificates = self.env["shred.certificate"].search([
            ("batch_id", "=", batch.id)])
        self.assertEqual(len(certificates), 2)
        self.assertEqual(
            set(certificates.mapped("partner_id").ids),
            {self.partner.id, partner_b.id})
        self.assertTrue(
            all(cert.name.startswith("CERT/") for cert in certificates))
        # Idempotent: a second generation creates nothing new.
        batch.action_generate_certificates()
        self.assertEqual(
            len(self.env["shred.certificate"].search([
                ("batch_id", "=", batch.id)])), 2)
        batch.action_destroy()
        self.assertEqual(batch.state, "destroyed")
        self.assertEqual(collection_a.status, "destroyed")
        self.assertEqual(container_a.status, "destroyed")
        self.assertEqual(container_b.status, "destroyed")

    def test_08_certificate_blocked_by_unresolved_seal_mismatch(self):
        site = self._site()
        container = self._container("TST-MISMATCH-001", site)
        collection = self._collection(site, status="received", lines=[{
            "container_id": container.id,
            "seal_out": "SEAL-OUT", "seal_in": "SEAL-IN-DIFFERENT",
        }])
        collection.invalidate_recordset(["seal_mismatch"])
        self.assertTrue(collection.seal_mismatch)
        batch = self.env["shred.destruction.batch"].create({
            "method": "Shredding",
            "collection_ids": [fields.Command.set(collection.ids)],
        })
        batch.action_generate_certificates()
        certificate = self.env["shred.certificate"].search([
            ("batch_id", "=", batch.id)], limit=1)
        self.assertTrue(certificate)
        with self.assertRaises(UserError):
            certificate.action_issue()
        self.assertEqual(certificate.state, "draft")
        collection.write({"exception_resolved": True})
        certificate.action_issue()
        self.assertEqual(certificate.state, "issued")

    def test_09_cron_generate_collections_due_rules_and_idempotence(self):
        contract = self._contract()
        due_site = self._site(name="Due Site")
        not_due_site = self._site(
            name="Not Due Site",
            weekday=(self.today.weekday() + 1) % 7)
        monthly_site = self._site(
            name="Monthly Due Site", frequency="monthly",
            day_of_month=self.today.day)
        self.env["shred.collection"].cron_generate_collections()

        def count(site):
            return self.env["shred.collection"].search_count([
                ("service_point_id", "=", site.id),
                ("scheduled_date", "=", self.today),
                ("status", "!=", "cancelled"),
            ])

        self.assertEqual(count(due_site), 1)
        self.assertEqual(count(not_due_site), 0)
        self.assertEqual(count(monthly_site), 1)
        generated = self.env["shred.collection"].search([
            ("service_point_id", "=", due_site.id),
            ("scheduled_date", "=", self.today),
        ], limit=1)
        self.assertEqual(generated.contract_id, contract)
        self.assertTrue(generated.route_id)
        # Idempotent second run.
        self.env["shred.collection"].cron_generate_collections()
        self.assertEqual(count(due_site), 1)
        self.assertEqual(count(monthly_site), 1)

    def test_10_monthly_invoicing_amounts_and_idempotence(self):
        prev_start, prev_end = self._prev_month()
        partner = self._partner("Invoicing Client")
        site = self._site(partner=partner, name="Invoice Site")
        contract = self._contract(
            partner=partner,
            date_start=prev_start - timedelta(days=30),
            date_end=prev_end + timedelta(days=90),
            lines=[
                {"container_type": "console", "quantity": 2,
                 "rental_price_monthly": 50.0, "collection_price": 10.0},
                {"container_type": "bin", "quantity": 1,
                 "rental_price_monthly": 20.0, "collection_price": 7.0},
            ])
        for index, status in enumerate(
                ("collected", "received", "destroyed")):
            self._collection(
                site, contract=contract, status=status,
                scheduled=prev_start + timedelta(days=2 + index))
        # Excluded from the count: planned in period + collected after.
        self._collection(
            site, contract=contract, status="planned",
            scheduled=prev_start + timedelta(days=5))
        self._collection(
            site, contract=contract, status="collected",
            scheduled=prev_end + timedelta(days=1))

        self.env["shred.contract"].cron_monthly_invoicing()
        invoices = self.env["account.move"].search([
            ("partner_id", "=", partner.id),
            ("invoice_origin", "=", contract.name),
            ("invoice_date", ">=", prev_start),
            ("invoice_date", "<=", prev_end),
        ])
        self.assertEqual(len(invoices), 1)
        # Rental 2*50 + 1*20 = 120 ; collections 3 * 10 (first line) = 30.
        self.assertAlmostEqual(invoices.amount_untaxed, 150.0)
        self.assertEqual(invoices.state, "draft")
        self.env["shred.contract"].cron_monthly_invoicing()
        self.assertEqual(len(self.env["account.move"].search([
            ("partner_id", "=", partner.id),
            ("invoice_origin", "=", contract.name),
            ("invoice_date", ">=", prev_start),
            ("invoice_date", "<=", prev_end),
        ])), 1)

    def test_11_sla_alert_flag_and_mail(self):
        self.env.user.partner_id.write({"email": "ops@shredding.example.com"})
        site = self._site()
        self._collection(
            site, status="received",
            scheduled=self.today - timedelta(days=10))
        # Build a dedicated batch to stay scoped to this test.
        old_collection = self.env["shred.collection"].search([
            ("service_point_id", "=", site.id),
            ("status", "=", "received"),
        ], limit=1)
        batch = self.env["shred.destruction.batch"].create({
            "method": "Shredding",
            "operator_id": self.env.user.id,
            "collection_ids": [fields.Command.set(old_collection.ids)],
        })
        mails_before = self.env["mail.mail"].search_count([
            ("email_to", "=", "ops@shredding.example.com")])
        self.env["shred.destruction.batch"].cron_sla_alerts()
        self.assertTrue(batch.sla_alert_sent)
        self.assertEqual(
            self.env["mail.mail"].search_count([
                ("email_to", "=", "ops@shredding.example.com")]),
            mails_before + 1)

    def test_12_dashboard_counts(self):
        before = self.env["shred.collection"].get_dashboard_data()
        site = self._site(name="Dashboard Site")
        container = self._container("TST-DASH-001", site)
        today_collection = self._collection(
            site, scheduled=self.today, lines=[{
                "container_id": container.id, "seal_out": "SEAL-DASH",
            }])
        mismatch_collection = self._collection(
            site, scheduled=self.today - timedelta(days=2),
            lines=[{
                "container_id": container.id,
                "seal_out": "SEAL-1", "seal_in": "SEAL-2",
            }])
        batch = self.env["shred.destruction.batch"].create({
            "method": "Shredding"})
        after = self.env["shred.collection"].get_dashboard_data()
        self.assertEqual(
            after["counts"]["collections_today"],
            before["counts"]["collections_today"] + 1)
        self.assertEqual(
            after["counts"]["seal_mismatches"],
            before["counts"]["seal_mismatches"] + 1)
        self.assertEqual(
            after["counts"]["batches_pending"],
            before["counts"]["batches_pending"] + 1)
        today_ids = [
            item["id"] for item in after["lists"]["today_collections"]]
        self.assertIn(today_collection.id, today_ids)
        alert_ids = [
            item["id"] for item in after["lists"]["seal_alerts"]]
        self.assertIn(mismatch_collection.id, alert_ids)
        batch_ids = [
            item["id"] for item in after["lists"]["pending_batches"]]
        self.assertIn(batch.id, batch_ids)
        self.assertEqual(len(after["activity"]), 14)
        self.assertEqual(
            after["currency"], self.env.company.currency_id.name)
        self.assertGreaterEqual(after["revenue_month"], 0.0)
        self.assertEqual(after["company"], self.env.company.name)

# -*- coding: utf-8 -*-
import ast
import calendar
import itertools
import os
from datetime import date, timedelta
from datetime import datetime as Datetime

try:  # Odoo 19 uses psycopg v3, Odoo 18 uses psycopg2
    from psycopg import errors as _pg_errors

    IntegrityError = _pg_errors.UniqueViolation
except ImportError:  # pragma: no cover - Odoo 18
    from psycopg2 import IntegrityError

from odoo.exceptions import ValidationError
from odoo.modules import get_module_path
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPrintFleet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._counter = itertools.count(1)
        cls.today = Datetime.now().date()

    # ------------------------------------------------------------------
    # Factories / date helpers (relative dates, never context_today)
    # ------------------------------------------------------------------
    def _unique(self, prefix):
        return "%s-%03d" % (prefix, next(self._counter))

    def _shifted_first(self, months):
        first = self.today.replace(day=1)
        year = first.year + (first.month - 1 + months) // 12
        month = (first.month - 1 + months) % 12 + 1
        return date(year, month, 1)

    def _period(self, months=0):
        return self._shifted_first(months).strftime("%Y-%m")

    def _reading_date(self, months=0, day=15):
        first = self._shifted_first(months)
        last_day = calendar.monthrange(first.year, first.month)[1]
        return date(first.year, first.month, min(day, last_day))

    def _period_last_day(self, months=0):
        first = self._shifted_first(months)
        return date(first.year, first.month,
                    calendar.monthrange(first.year, first.month)[1])

    def _partner(self, name=None, email=None):
        return self.env["res.partner"].create({
            "name": name or self._unique("PF Customer"),
            "is_company": True,
            "email": email or ("%s@example.com" % self._unique("pf")),
        })

    def _site(self, partner=None, code=None):
        return self.env["print.site"].create({
            "name": "Site %s" % (code or self._unique("S")),
            "code": code or self._unique("PF"),
            "partner_id": (partner or self._partner()).id,
        })

    def _device(self, site, serial=None, initial_bw=0, initial_color=0,
                status="active"):
        return self.env["print.device"].create({
            "name": self._unique("Device"),
            "serial_number": serial or self._unique("SER"),
            "brand": "Canon",
            "model": "TestModel",
            "site_id": site.id,
            "status": status,
            "initial_index_bw": initial_bw,
            "initial_index_color": initial_color,
        })

    def _contract(self, device, price_bw=0.008, price_color=0.045,
                  minimum=25.0, state="active", start=None, end=False,
                  user=None):
        return self.env["print.contract"].create({
            "device_id": device.id,
            "user_id": (user or self.env.user).id,
            "start_date": start or self._shifted_first(-2),
            "end_date": end,
            "state": state,
            "price_per_page_bw": price_bw,
            "price_per_page_color": price_color,
            "minimum_monthly_amount": minimum,
        })

    def _reading(self, device, contract, day, index_bw, index_color):
        return self.env["print.meter.reading"].create({
            "device_id": device.id,
            "contract_id": contract.id,
            "reading_date": day,
            "index_bw": index_bw,
            "index_color": index_color,
        })

    def _sale_journal(self):
        journal = self.env["account.journal"].search([
            ("type", "=", "sale"),
            ("company_id", "=", self.env.company.id),
        ], limit=1)
        if not journal:
            journal = self.env["account.journal"].create({
                "name": "PrintFleet Test Sales",
                "code": "PFSALE",
                "type": "sale",
                "company_id": self.env.company.id,
            })
        return journal

    def _mails_for(self, token):
        return self.env["mail.mail"].search(
            [("subject", "ilike", token)])

    # ------------------------------------------------------------------
    # AT-01 (backend part): manifest, groups, no tree / &nbsp;, digits
    # ------------------------------------------------------------------
    def test_at01_manifest_groups_and_markup(self):
        module_path = get_module_path("print_fleet_manager")
        self.assertTrue(module_path)
        with open(os.path.join(module_path, "__manifest__.py"),
                  encoding="utf-8") as handle:
            content = handle.read()
        info = ast.literal_eval(content[content.index("{"):])
        self.assertEqual(
            set(info.get("depends", [])),
            {"base", "account", "mail", "web"})
        self.assertTrue(self.env.ref(
            "print_fleet_manager.print_fleet_group_user"))
        self.assertTrue(self.env.ref(
            "print_fleet_manager.print_fleet_group_manager"))
        # Click prices MUST keep 4 decimals (specification §14). They are
        # Float(16, 4): a Monetary with currency would round to 2 decimals.
        contract_fields = self.env["print.contract"]._fields
        for price_field in ("price_per_page_bw", "price_per_page_color"):
            field = contract_fields[price_field]
            self.assertEqual(field.type, "float")
            digits = getattr(field, "digits", None)
            if digits is not None:  # attribute present on Odoo 18
                self.assertEqual(digits, (16, 4))
        root = get_module_path("print_fleet_manager")
        self.assertTrue(root)
        for dirpath, _dirs, files in os.walk(root):
            for filename in files:
                if not filename.endswith(".xml"):
                    continue
                with open(os.path.join(dirpath, filename),
                          encoding="utf-8") as handle:
                    content = handle.read()
                self.assertNotIn("<tree", content, filename)
                self.assertNotIn("&nbsp;", content, filename)

    # ------------------------------------------------------------------
    # AT-02: duplicate serial
    # ------------------------------------------------------------------
    def test_at02_duplicate_serial_same_company(self):
        site = self._site()
        device = self._device(site, serial=self._unique("DUP"))
        raised = False
        try:
            with self.cr.savepoint():
                self._device(site, serial=device.serial_number)
                self.env.flush_all()
        except (IntegrityError, ValidationError):
            raised = True
        self.assertTrue(raised)

    def test_at02_same_serial_other_company_ok(self):
        site = self._site()
        serial = self._unique("XCO")
        self._device(site, serial=serial)
        other_company = self.env["res.company"].create({
            "name": self._unique("Other Co")})
        other_partner = self.env["res.partner"].create({
            "name": self._unique("Other Partner"), "is_company": True})
        other_site = self.env["print.site"].create({
            "name": self._unique("Other Site"),
            "code": self._unique("OTH"),
            "partner_id": other_partner.id,
            "company_id": other_company.id,
        })
        other_device = self.env["print.device"].create({
            "name": "Other device",
            "serial_number": serial,
            "site_id": other_site.id,
            "company_id": other_company.id,
        })
        self.assertTrue(other_device.exists())

    # ------------------------------------------------------------------
    # AT-03: contract dates, overlap, sequence
    # ------------------------------------------------------------------
    def test_at03_contract_dates_and_sequence(self):
        site = self._site()
        device = self._device(site)
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                self._contract(
                    device, start=date(2026, 3, 10),
                    end=date(2026, 3, 1))
        contract = self._contract(device, state="draft")
        self.assertTrue(contract.name.startswith("PF/"))
        self.assertIn(str(self.today.year), contract.name)

    def test_at03_overlapping_active_contract_refused(self):
        site = self._site()
        device = self._device(site)
        self._contract(device, state="active")
        second = self._contract(device, state="draft")
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                second.action_activate()

    # ------------------------------------------------------------------
    # AT-04: decreasing indexes, retroactive insertion
    # ------------------------------------------------------------------
    def test_at04_decreasing_index_refused(self):
        site = self._site()
        device = self._device(site, initial_bw=100, initial_color=100)
        contract = self._contract(device)
        self._reading(device, contract, self._reading_date(-2), 500, 300)
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                self._reading(device, contract,
                              self._reading_date(-1), 400, 350)
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                self._reading(device, contract,
                              self._reading_date(-1), 600, 250)

    def test_at04_retroactive_insertion_breaking_next_refused(self):
        site = self._site()
        device = self._device(site)
        contract = self._contract(device)
        self._reading(device, contract, self._reading_date(-3), 1000, 1000)
        self._reading(device, contract, self._reading_date(-1), 3000, 3000)
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                self._reading(device, contract,
                              self._reading_date(-2), 3500, 2000)

    # ------------------------------------------------------------------
    # AT-05: one reading per device and period
    # ------------------------------------------------------------------
    def test_at05_duplicate_period_refused(self):
        site = self._site()
        device = self._device(site)
        contract = self._contract(device)
        self._reading(device, contract, self._reading_date(-1, 10),
                      100, 100)
        raised = False
        try:
            with self.cr.savepoint():
                self._reading(device, contract,
                              self._reading_date(-1, 20), 200, 200)
                self.env.flush_all()
        except (IntegrityError, ValidationError):
            raised = True
        self.assertTrue(raised)

    # ------------------------------------------------------------------
    # AT-06: first reading basis + chain recompute on insertion
    # ------------------------------------------------------------------
    def test_at06_first_reading_and_chain(self):
        site = self._site()
        device = self._device(site, initial_bw=5000, initial_color=1000)
        contract = self._contract(device)
        first = self._reading(device, contract, self._reading_date(-3),
                              6500, 1300)
        self.assertEqual(first.pages_bw, 1500)
        self.assertEqual(first.pages_color, 300)
        third = self._reading(device, contract, self._reading_date(-1),
                              7000, 1500)
        self.assertEqual(third.pages_bw, 500)
        middle = self._reading(device, contract, self._reading_date(-2),
                               6800, 1400)
        middle.invalidate_recordset()
        third.invalidate_recordset()
        device.invalidate_recordset()
        self.assertEqual(middle.pages_bw, 300)
        self.assertEqual(middle.pages_color, 100)
        self.assertEqual(third.previous_index_bw, 6800)
        self.assertEqual(third.pages_bw, 200)
        self.assertEqual(third.pages_color, 100)
        self.assertEqual(device.counter_bw_current, 7000)
        self.assertEqual(device.counter_color_current, 1500)
        self.assertEqual(device.last_reading_id, third)

    # ------------------------------------------------------------------
    # AT-07 / AT-08: amounts and monthly minimum
    # ------------------------------------------------------------------
    def test_at07_amounts_above_minimum(self):
        site = self._site()
        device = self._device(site)
        contract = self._contract(device)
        reading = self._reading(device, contract, self._reading_date(-1),
                                1500, 350)
        self.assertAlmostEqual(reading.amount_clicks, 27.75, places=2)
        self.assertAlmostEqual(reading.amount_billed, 27.75, places=2)
        self.assertFalse(reading.minimum_applied)

    def test_at08_monthly_minimum_applied(self):
        site = self._site()
        device = self._device(site)
        contract = self._contract(device)
        reading = self._reading(device, contract, self._reading_date(-1),
                                800, 100)
        self.assertAlmostEqual(reading.amount_clicks, 10.90, places=2)
        self.assertAlmostEqual(reading.amount_billed, 25.00, places=2)
        self.assertTrue(reading.minimum_applied)

    # ------------------------------------------------------------------
    # AT-09: anomaly threshold, global then per-device override
    # ------------------------------------------------------------------
    def test_at09_anomaly_thresholds(self):
        param = self.env["ir.config_parameter"].sudo()
        set_param = getattr(param, "set_param", None)
        if set_param:
            set_param("print_fleet.anomaly_threshold_pages", "10000")
        else:  # Odoo 20 removed set_param()
            record = param.search(
                [("key", "=", "print_fleet.anomaly_threshold_pages")],
                limit=1)
            if record:
                record.write({"value": "10000"})
            else:
                param.create({
                    "key": "print_fleet.anomaly_threshold_pages",
                    "value": "10000",
                })
        site = self._site()
        device = self._device(site)
        contract = self._contract(device)
        reading = self._reading(device, contract, self._reading_date(-1),
                                15000, 10)
        self.assertTrue(reading.is_anomaly)
        self.assertEqual(reading.anomaly_threshold_used, 10000)
        device.write({"anomaly_threshold_pages": 20000})
        reading.invalidate_recordset()
        self.assertFalse(reading.is_anomaly)
        self.assertEqual(reading.anomaly_threshold_used, 20000)

    # ------------------------------------------------------------------
    # AT-10 -> AT-13, AT-21, AT-22: invoicing
    # ------------------------------------------------------------------
    def test_at10_incomplete_billing_creates_nothing(self):
        self._sale_journal()
        site = self._site()
        device1 = self._device(site)
        device2 = self._device(site)
        contract1 = self._contract(device1)
        self._contract(device2)
        self._reading(device1, contract1, self._period_last_day(-1),
                      1000, 100)
        period_rec = self.env["print.billing.period"].ensure_period(
            site, self._period(-1))
        result = period_rec.action_generate_invoice()
        self.assertFalse(result)
        self.assertEqual(period_rec.state, "incomplete")
        self.assertEqual(period_rec.missing_device_count, 1)
        self.assertIn(device2.serial_number,
                      period_rec.incomplete_reason or "")
        ref = "PF-%s-%s" % (site.code, self._period(-1))
        self.assertFalse(self.env["account.move"].search(
            [("ref", "=", ref)]))

    def test_at11_complete_billing_lines_and_snapshots(self):
        self._sale_journal()
        site = self._site()
        device1 = self._device(site)
        device2 = self._device(site)
        contract1 = self._contract(device1, minimum=25.0)
        contract2 = self._contract(device2, minimum=40.0)
        reading1 = self._reading(device1, contract1,
                                 self._period_last_day(-1), 1500, 350)
        reading2 = self._reading(device2, contract2,
                                 self._period_last_day(-1), 800, 100)
        period_rec = self.env["print.billing.period"].ensure_period(
            site, self._period(-1))
        invoice = period_rec.action_generate_invoice()
        self.assertTrue(invoice)
        self.assertEqual(invoice.move_type, "out_invoice")
        self.assertEqual(invoice.partner_id, site.partner_id)
        self.assertEqual(invoice.ref,
                         "PF-%s-%s" % (site.code, self._period(-1)))
        self.assertEqual(period_rec.state, "generated")
        expected = reading1.amount_billed + reading2.amount_billed
        self.assertAlmostEqual(invoice.amount_untaxed, expected, delta=0.01)
        names = " | ".join(invoice.invoice_line_ids.mapped("name"))
        self.assertIn("%s (%s) - %s - NB" % (
            device1.serial_number, device1.brand_model,
            self._period(-1)), names)
        self.assertIn("%s (%s) - %s - Couleur" % (
            device1.serial_number, device1.brand_model,
            self._period(-1)), names)
        # Minimum adjustment only on the machine under its minimum.
        self.assertIn(device2.serial_number, names)
        self.assertNotIn(device1.serial_number + " - Monthly minimum",
                         names)
        self.assertTrue(any(
            device2.serial_number in line.name and
            "minimum" in line.name.lower()
            for line in invoice.invoice_line_ids))
        reading1.invalidate_recordset()
        reading2.invalidate_recordset()
        self.assertEqual(reading1.billing_period_id, period_rec)
        self.assertAlmostEqual(reading1.price_bw_snapshot, 0.008, places=4)
        self.assertAlmostEqual(reading2.minimum_snapshot, 40.0, places=2)

    def test_at12_generation_is_idempotent(self):
        self._sale_journal()
        site = self._site()
        device = self._device(site)
        contract = self._contract(device)
        self._reading(device, contract, self._period_last_day(-1),
                      1500, 350)
        period_rec = self.env["print.billing.period"].ensure_period(
            site, self._period(-1))
        first = period_rec.action_generate_invoice()
        second = period_rec.action_generate_invoice()
        self.assertEqual(first, second)
        ref = "PF-%s-%s" % (site.code, self._period(-1))
        moves = self.env["account.move"].search([("ref", "=", ref)])
        self.assertEqual(len(moves), 1)
        # Cron twice (on the 1st of the current month): still one invoice.
        self.env["print.billing.period"].cron_generate_previous_period(
            today=self.today.replace(day=1))
        self.env["print.billing.period"].cron_generate_previous_period(
            today=self.today.replace(day=1))
        moves = self.env["account.move"].search([("ref", "=", ref)])
        self.assertEqual(len(moves), 1)
        periods = self.env["print.billing.period"].search([
            ("site_id", "=", site.id), ("period", "=", self._period(-1))])
        self.assertEqual(len(periods), 1)
        self.assertEqual(periods.state, "generated")

    def test_at13_billed_reading_is_locked(self):
        self._sale_journal()
        site = self._site()
        device = self._device(site)
        contract = self._contract(device)
        reading = self._reading(device, contract,
                                self._period_last_day(-1), 1500, 350)
        period_rec = self.env["print.billing.period"].ensure_period(
            site, self._period(-1))
        period_rec.action_generate_invoice()
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                reading.write({"index_bw": 1600})
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                reading.unlink()

    def test_at21_retired_device_excluded_from_due(self):
        self._sale_journal()
        site = self._site()
        active_device = self._device(site)
        retired_device = self._device(site, status="retired")
        contract1 = self._contract(active_device)
        self._contract(retired_device)
        self._reading(active_device, contract1,
                      self._period_last_day(-1), 1000, 100)
        period_rec = self.env["print.billing.period"].ensure_period(
            site, self._period(-1))
        invoice = period_rec.action_generate_invoice()
        self.assertTrue(invoice)
        self.assertEqual(period_rec.missing_device_count, 0)

    def test_at22_zero_pages_bills_only_the_minimum(self):
        self._sale_journal()
        site = self._site()
        device = self._device(site, initial_bw=1000, initial_color=500)
        contract = self._contract(device, minimum=25.0)
        reading = self._reading(device, contract,
                                self._period_last_day(-1), 1000, 500)
        self.assertAlmostEqual(reading.amount_billed, 25.0, places=2)
        period_rec = self.env["print.billing.period"].ensure_period(
            site, self._period(-1))
        invoice = period_rec.action_generate_invoice()
        self.assertTrue(invoice)
        self.assertEqual(len(invoice.invoice_line_ids), 1)
        line = invoice.invoice_line_ids[0]
        self.assertIn(device.serial_number, line.name)
        self.assertIn("minimum", line.name.lower())
        self.assertAlmostEqual(line.price_unit, 25.0, places=2)

    # ------------------------------------------------------------------
    # AT-14 / AT-15: reminder and relaunch crons
    # ------------------------------------------------------------------
    def test_at14_reminder_jminus3_once(self):
        site_name = self._unique("ReminderSite")
        partner = self._partner(email=self._unique("remind") + "@ex.com")
        site = self.env["print.site"].create({
            "name": site_name,
            "code": self._unique("REM"),
            "partner_id": partner.id,
        })
        device = self._device(site)
        self._contract(device)
        jminus3 = self._period_last_day(0) - timedelta(days=3)
        cron = self.env["print.billing.period"]
        cron.cron_remind_readings(today=jminus3)
        mails = self._mails_for(site_name)
        self.assertEqual(len(mails), 1)
        self.assertIn(device.serial_number, mails.body_html or "")
        self.assertEqual(mails.email_to, partner.email)
        cron.cron_remind_readings(today=jminus3)
        self.assertEqual(len(self._mails_for(site_name)), 1)

    def test_at15_relaunch_jplus1_once_per_day(self):
        site_name = self._unique("RelaunchSite")
        partner = self._partner(email=self._unique("rel") + "@ex.com")
        site = self.env["print.site"].create({
            "name": site_name,
            "code": self._unique("REL"),
            "partner_id": partner.id,
        })
        device = self._device(site)
        self._contract(device)
        period_rec = self.env["print.billing.period"].ensure_period(
            site, self._period(-1))
        period_rec.action_generate_invoice()
        self.assertEqual(period_rec.state, "incomplete")
        second_of_month = self.today.replace(day=1) + timedelta(days=1)
        cron = self.env["print.billing.period"]
        cron.cron_relaunch_missing(today=second_of_month)
        mails = self._mails_for(site_name)
        self.assertEqual(len(mails), 1)
        self.assertIn(device.serial_number, mails.body_html or "")
        period_rec.invalidate_recordset()
        self.assertEqual(period_rec.last_relaunch_date, second_of_month)
        cron.cron_relaunch_missing(today=second_of_month)
        self.assertEqual(len(self._mails_for(site_name)), 1)

    # ------------------------------------------------------------------
    # AT-16: contract expiry cron
    # ------------------------------------------------------------------
    def test_at16_contract_expiry_cron(self):
        user_email = self._unique("owner") + "@ex.com"
        owner = self.env["res.users"].create({
            "name": self._unique("Owner"),
            "login": user_email,
            "email": user_email,
        })
        site = self._site()
        expired_device = self._device(site)
        expiring_device = self._device(site)
        expired = self._contract(
            expired_device, end=self.today - timedelta(days=1))
        expiring = self._contract(
            expiring_device, end=self.today + timedelta(days=20),
            user=owner)
        self.assertNotIn("company_id", self.env["mail.mail"]._fields)
        cron = self.env["print.contract"]
        cron.cron_contract_expiry_alerts(today=self.today)
        expired.invalidate_recordset()
        expiring.invalidate_recordset()
        self.assertEqual(expired.state, "expired")
        self.assertEqual(expiring.expiry_alert_sent_date, self.today)
        mails = self.env["mail.mail"].search(
            [("email_to", "=", user_email)])
        self.assertEqual(len(mails), 1)
        cron.cron_contract_expiry_alerts(today=self.today)
        mails = self.env["mail.mail"].search(
            [("email_to", "=", user_email)])
        self.assertEqual(len(mails), 1)

    # ------------------------------------------------------------------
    # AT-17: dashboard frozen keys and counters
    # ------------------------------------------------------------------
    def test_at17_dashboard_data(self):
        self._sale_journal()
        Reading = self.env["print.meter.reading"]
        before = Reading.get_dashboard_data()
        site = self._site()
        anomaly_device = self._device(site)
        missing_device = self._device(site)
        expiring_device = self._device(site)
        contract_a = self._contract(anomaly_device)
        self._contract(missing_device)
        expiring_contract = self._contract(
            expiring_device, end=self.today + timedelta(days=10))
        anomaly_reading = self._reading(
            anomaly_device, contract_a, self._reading_date(0), 20000, 10)
        self.assertTrue(anomaly_reading.is_anomaly)

        data = Reading.get_dashboard_data()
        for key in (
                "period_current", "period_previous", "machines_active",
                "missing_current_count", "missing_current_devices",
                "current_period_draft_revenue", "anomalies_count",
                "anomalies", "contracts_expiring_30d_count",
                "contracts_expiring", "incomplete_periods_count",
                "currency_symbol"):
            self.assertIn(key, data)
        self.assertEqual(data["period_current"], self._period(0))
        self.assertEqual(data["period_previous"], self._period(-1))
        self.assertEqual(data["machines_active"],
                         before["machines_active"] + 3)
        self.assertEqual(data["missing_current_count"],
                         before["missing_current_count"] + 2)
        missing_serials = [
            item["serial_number"] for item in data["missing_current_devices"]]
        self.assertIn(missing_device.serial_number, missing_serials)
        self.assertIn(expiring_device.serial_number, missing_serials)
        self.assertEqual(data["anomalies_count"],
                         before["anomalies_count"] + 1)
        anomaly_ids = [item["reading_id"] for item in data["anomalies"]]
        self.assertIn(anomaly_reading.id, anomaly_ids)
        expiring_ids = [
            item["contract_id"] for item in data["contracts_expiring"]]
        self.assertIn(expiring_contract.id, expiring_ids)
        self.assertEqual(data["currency_symbol"],
                         self.env.company.currency_id.symbol or "")

        # Draft revenue of the current period follows generated invoices.
        complete_device = self._device(site)
        contract_c = self._contract(complete_device)
        self._reading(complete_device, contract_c,
                      self._period_last_day(0), 1500, 350)
        # Remaining due devices of this site still miss current readings:
        # generate on a dedicated complete site instead.
        site2 = self._site()
        device2 = self._device(site2)
        contract2 = self._contract(device2)
        self._reading(device2, contract2, self._period_last_day(0),
                      1500, 350)
        period2 = self.env["print.billing.period"].ensure_period(
            site2, self._period(0))
        invoice = period2.action_generate_invoice()
        self.assertTrue(invoice)
        after = Reading.get_dashboard_data()
        self.assertAlmostEqual(
            after["current_period_draft_revenue"] -
            data["current_period_draft_revenue"],
            invoice.amount_untaxed, delta=0.01)

    # ------------------------------------------------------------------
    # AT-18: service visit closure gate and parts total
    # ------------------------------------------------------------------
    def test_at18_service_visit_gate_and_parts(self):
        site = self._site()
        device = self._device(site)
        visit = self.env["print.service.visit"].create({
            "device_id": device.id,
            "visit_type": "breakdown",
            "part_line_ids": [
                (0, 0, {"description": "Fuser", "quantity": 2.0,
                        "unit_price": 10.0}),
                (0, 0, {"description": "Roller", "quantity": 1.0,
                        "unit_price": 5.0}),
            ],
        })
        self.assertTrue(visit.name.startswith("PV/"))
        visit.invalidate_recordset()
        self.assertAlmostEqual(visit.parts_total, 25.0, places=2)
        visit.action_start()
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                visit.action_done()
        visit.write({"resolution": "Fuser replaced, tests OK."})
        visit.action_done()
        self.assertEqual(visit.state, "done")
        self.assertTrue(visit.done_date)

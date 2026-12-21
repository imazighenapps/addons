# -*- coding: utf-8 -*-
import itertools
from datetime import date

from odoo.tests import TransactionCase, tagged
from odoo.exceptions import AccessError


@tagged("post_install", "-at_install")
class TestPrintFleetAccess(TransactionCase):
    """AT-19: multi-company rules and group access matrix (spec §11)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._counter = itertools.count(1)
        cls.main_company = cls.env.company
        cls.other_company = cls.env["res.company"].create({
            "name": "PrintFleet Other Company"})
        cls.group_user = cls.env.ref(
            "print_fleet_manager.print_fleet_group_user")
        cls.group_manager = cls.env.ref(
            "print_fleet_manager.print_fleet_group_manager")
        cls.group_internal = cls.env.ref("base.group_user")

        def make_user(name, company, groups):
            login = "pf-%s-%s@example.com" % (
                name.lower().replace(" ", "-"), next(cls._counter))
            # groups_id on 18, group_ids on later series (checked at runtime).
            user_fields = cls.env["res.users"]._fields
            groups_field = next(
                name for name in ("groups_id", "group_ids", "groups")
                if name in user_fields)
            return cls.env["res.users"].create({
                "name": name,
                "login": login,
                "email": login,
                "company_id": company.id,
                "company_ids": [(6, 0, [company.id])],
                groups_field: [(6, 0, groups.ids)],
            })

        cls.fleet_user = make_user(
            "Fleet User", cls.main_company,
            cls.group_internal | cls.group_user)
        cls.fleet_manager = make_user(
            "Fleet Manager", cls.main_company,
            cls.group_internal | cls.group_manager)
        cls.other_company_user = make_user(
            "Other Company User", cls.other_company,
            cls.group_internal | cls.group_user)
        cls.plain_user = make_user(
            "Plain User", cls.main_company, cls.group_internal)

        partner = cls.env["res.partner"].create({
            "name": "Access Test Customer", "is_company": True})
        cls.site = cls.env["print.site"].create({
            "name": "Access Test Site",
            "code": "ACCTEST",
            "partner_id": partner.id,
        })
        cls.device = cls.env["print.device"].create({
            "name": "Access device",
            "serial_number": "ACC-001",
            "site_id": cls.site.id,
        })
        cls.contract = cls.env["print.contract"].create({
            "device_id": cls.device.id,
            "start_date": date(2026, 1, 1),
            "state": "active",
            "price_per_page_bw": 0.008,
            "price_per_page_color": 0.045,
            "minimum_monthly_amount": 25.0,
        })
        cls.reading = cls.env["print.meter.reading"].create({
            "device_id": cls.device.id,
            "contract_id": cls.contract.id,
            "reading_date": date(2026, 1, 31),
            "index_bw": 1000,
            "index_color": 100,
        })

    def test_manager_implies_user_group(self):
        self.assertIn(self.group_user, self.group_manager.implied_ids)

    def test_other_company_user_cannot_see_main_company_records(self):
        env = self.env(user=self.other_company_user)
        self.assertFalse(env["print.device"].search(
            [("serial_number", "=", "ACC-001")]))
        self.assertFalse(env["print.site"].search(
            [("code", "=", "ACCTEST")]))
        self.assertFalse(env["print.meter.reading"].search(
            [("device_id", "=", self.device.id)]))

    def test_user_without_print_group_has_no_access(self):
        env = self.env(user=self.plain_user)
        with self.assertRaises(AccessError):
            env["print.device"].search([])

    def test_fleet_user_read_only_on_contracts(self):
        env = self.env(user=self.fleet_user)
        self.assertTrue(env["print.contract"].browse(
            self.contract.id).exists())
        with self.assertRaises(AccessError):
            self.contract.with_user(self.fleet_user).write(
                {"price_per_page_bw": 0.009})

    def test_fleet_user_cannot_delete_device(self):
        with self.assertRaises(AccessError):
            self.device.with_user(self.fleet_user).unlink()

    def test_fleet_user_can_enter_reading(self):
        reading = self.env["print.meter.reading"].with_user(
            self.fleet_user).create({
                "device_id": self.device.id,
                "contract_id": self.contract.id,
                "reading_date": date(2026, 2, 28),
                "index_bw": 1500,
                "index_color": 150,
            })
        self.assertTrue(reading.exists())
        self.assertEqual(reading.pages_bw, 500)

    def test_manager_can_delete_reading(self):
        reading = self.env["print.meter.reading"].with_user(
            self.fleet_manager).create({
                "device_id": self.device.id,
                "contract_id": self.contract.id,
                "reading_date": date(2026, 3, 31),
                "index_bw": 2000,
                "index_color": 200,
            })
        reading.with_user(self.fleet_manager).unlink()
        self.assertFalse(reading.exists())

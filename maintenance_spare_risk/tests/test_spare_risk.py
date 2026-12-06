# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMaintenanceSpareRisk(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.vendor = cls.env["res.partner"].create({"name": "Spare Vendor", "supplier_rank": 1})
        cls.alt_vendor = cls.env["res.partner"].create({"name": "Alt Vendor", "supplier_rank": 1})
        cls.product = cls.env["product.product"].create({
            "name": "Critical Bearing",
            "type": "consu",
        })
        cls.equipment = cls.env["maintenance.equipment"].create({
            "name": "Press A",
            "company_id": cls.company.id,
        })
        cls.profile = cls.env["spare.risk.profile"].create({
            "product_id": cls.product.id,
            "company_id": cls.company.id,
            "warehouse_id": cls.warehouse.id if cls.warehouse else False,
            "criticality": "4",
            "min_qty": 2.0,
            "safety_qty": 4.0,
            "target_qty": 6.0,
            "lead_time_days": 21,
            "vendor_id": cls.vendor.id,
        })
        cls.env["spare.equipment.link"].create({
            "profile_id": cls.profile.id,
            "equipment_id": cls.equipment.id,
            "min_qty": 1.0,
        })

    def test_01_profile_name_and_constraints(self):
        self.assertIn("Critical Bearing", self.profile.name)
        with self.assertRaises(ValidationError):
            self.profile.write({"safety_qty": 1.0, "min_qty": 2.0})

    def test_02_snapshot_compute_creates_recommendation(self):
        snapshot = self.env["spare.risk.snapshot"].create_from_profile(self.profile)
        self.assertTrue(snapshot.risk_score >= 0)
        self.assertIn(snapshot.risk_level, ["low", "medium", "high", "critical"])
        self.assertTrue(snapshot.breakdown)
        if snapshot.recommendation_type != "none":
            self.assertTrue(snapshot.recommendation_id)
            self.assertEqual(snapshot.recommendation_id.profile_id, self.profile)

    def test_03_alternative_reduces_risk_penalty(self):
        snap_no_alt = self.env["spare.risk.snapshot"]._compute_score(self.profile, 0.0, 0.0)
        self.env["spare.vendor.option"].create({
            "profile_id": self.profile.id,
            "vendor_id": self.alt_vendor.id,
            "lead_time_days": 10,
            "price": 15.0,
        })
        snap_alt = self.env["spare.risk.snapshot"]._compute_score(self.profile, 0.0, 0.0)
        self.assertLessEqual(snap_alt["risk_score"], snap_no_alt["risk_score"])

    def test_04_recommendation_workflow(self):
        snapshot = self.env["spare.risk.snapshot"].create_from_profile(self.profile)
        rec = snapshot.recommendation_id
        if not rec:
            rec = self.env["spare.recommendation"].create({
                "profile_id": self.profile.id,
                "recommendation_type": "replenish",
                "risk_level": "high",
                "quantity": 2,
            })
        rec.action_ack()
        self.assertEqual(rec.state, "ack")
        rec.action_done()
        self.assertEqual(rec.state, "done")

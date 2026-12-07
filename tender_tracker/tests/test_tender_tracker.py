# -*- coding: utf-8 -*-
from datetime import datetime, timedelta

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestTenderTracker(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tender = cls.env["tender.tender"].create({
            "name": "Town hall roof renovation",
            "reference": "AO-2026-042",
            "contracting_authority": "Demo Municipality",
            "estimated_amount": 250000.0,
            "submission_deadline": datetime.now() + timedelta(days=20),
        })

    def test_generate_checklist(self):
        self.tender.action_generate_checklist()
        self.assertTrue(len(self.tender.checklist_ids) >= 5)
        self.assertEqual(self.tender.checklist_progress, 0.0)

    def test_checklist_progress(self):
        self.tender.action_generate_checklist()
        first = self.tender.checklist_ids.sorted("sequence")[0]
        first.done = True
        self.assertGreater(self.tender.checklist_progress, 0.0)

    def test_days_left(self):
        self.assertAlmostEqual(self.tender.days_left, 20, delta=1)

    def test_mark_submitted(self):
        self.tender.action_mark_submitted()
        self.assertEqual(self.tender.status, "submitted")
        self.assertTrue(self.tender.submitted_date)

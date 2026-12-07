# -*- coding: utf-8 -*-
from datetime import date, timedelta

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


def days_from_today(days):
    return (date.today() + timedelta(days=days)).isoformat()


@tagged("post_install", "-at_install")
class TestSubcontractorAttestation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Demo Subcontractor SARL", "is_company": True,
        })
        cls.profile = cls.env["subcontractor.subcontractor"].create({
            "partner_id": cls.partner.id,
        })

    def _attestation(self, doc_type, expiry_days, profile=None):
        return self.env["subcontractor.attestation"].create({
            "subcontractor_id": (profile or self.profile).id,
            "doc_type": doc_type,
            "name": "%s document" % doc_type,
            "expiry_date": days_from_today(expiry_days),
        })

    def test_missing_documents_status(self):
        self.assertEqual(self.profile.status, "missing")

    def test_compliant_status(self):
        self._attestation("urssaf", 180)
        self._attestation("tax", 180)
        self._attestation("decennial", 365)
        self.assertEqual(self.profile.status, "compliant")

    def test_expired_status(self):
        self._attestation("urssaf", 180)
        self._attestation("tax", -10)
        self._attestation("decennial", 365)
        self.assertEqual(self.profile.status, "expired")

    def test_situation_blocked_when_non_compliant(self):
        customer = self.env["res.partner"].create({
            "name": "Blocking Customer", "is_company": True,
        })
        contract = self.env["btp.contract"].create({
            "name": "Blocking contract",
            "partner_id": customer.id,
            "line_ids": [(0, 0, {
                "name": "Works", "quantity": 10.0, "unit_price": 100.0,
            })],
        })
        situation = self.env["btp.situation"].create({
            "name": "Situation-blocking-test",
            "contract_id": contract.id,
            "date_from": "2026-01-01",
            "date_to": "2026-01-31",
            "subcontractor_id": self.profile.id,
        })
        situation.action_generate_lines()
        with self.assertRaises(ValidationError):
            situation.action_validate()

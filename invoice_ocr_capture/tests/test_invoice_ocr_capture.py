# -*- coding: utf-8 -*-
import base64
import json
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


class _FakeResponse:
    status_code = 200
    text = ""

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return {"choices": [{"message": {"content": json.dumps(self._payload)}}]}


@tagged("post_install", "-at_install")
class TestInvoiceOcrCapture(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provider = cls.env["invoice.ocr.provider"].create({
            "name": "Test provider",
            "endpoint_url": "https://api.openai.com/v1",
            "api_key": "test-key",
            "model_name": "gpt-4o-mini",
            "is_default": True,
        })

    def _make_capture(self):
        vals = {
            "name": "invoice.png",
            "type": "binary",
            "mimetype": "image/png",
        }
        raw = b"\x89PNG\r\n fake image bytes"
        if "raw" in self.env["ir.attachment"]._fields:
            vals["raw"] = raw
        else:
            vals["datas"] = base64.b64encode(raw)
        attachment = self.env["ir.attachment"].create(vals)
        return self.env["invoice.ocr.capture"].create({
            "document_ids": [(6, 0, [attachment.id])],
        })

    def test_parse_json_content(self):
        capture = self.env["invoice.ocr.capture"]
        parsed = capture._parse_json_content('```json\n{"a": 1, "b": "x"}\n```')
        self.assertEqual(parsed, {"a": 1, "b": "x"})

    def test_extract_and_create_bill(self):
        capture = self._make_capture()
        payload = {
            "supplier_name": "Acme Supplies",
            "supplier_vat": "BE9999999999",
            "invoice_number": "INV-2026-900",
            "invoice_date": "2026-01-15",
            "due_date": "2026-02-14",
            "currency_code": "EUR",
            "amount_untaxed": 200.0,
            "amount_tax": 42.0,
            "amount_total": 242.0,
            "confidence": 95.0,
            "lines": [
                {"description": "Office supplies", "quantity": 2, "price_unit": 100.0},
            ],
        }
        with patch("requests.post", return_value=_FakeResponse(payload)):
            capture.action_extract()
        self.assertEqual(capture.state, "extracted")
        self.assertEqual(capture.invoice_number, "INV-2026-900")
        self.assertEqual(len(capture.line_ids), 1)
        capture.action_match_partner()
        self.assertTrue(capture.partner_id)
        capture.action_create_bill()
        self.assertTrue(capture.bill_id)
        self.assertEqual(capture.bill_id.move_type, "in_invoice")
        self.assertEqual(capture.bill_id.state, "draft")

    def test_duplicate_guard(self):
        partner = self.env["res.partner"].create({
            "name": "Dup Supplier", "is_company": True,
        })
        capture1 = self._make_capture()
        capture1.write({
            "state": "extracted", "partner_id": partner.id,
            "supplier_name": "Dup Supplier", "invoice_number": "DUP-1",
            "amount_untaxed": 100.0, "amount_total": 100.0,
        })
        capture1.action_create_bill()
        capture2 = self._make_capture()
        capture2.write({
            "state": "extracted", "partner_id": partner.id,
            "supplier_name": "Dup Supplier", "invoice_number": "DUP-1",
            "amount_untaxed": 100.0, "amount_total": 100.0,
        })
        with self.assertRaises(ValidationError):
            capture2.action_create_bill()

    def test_validation_workbench(self):
        capture = self._make_capture()
        capture.write({
            "state": "extracted",
            "supplier_name": "Workbench Supplier",
            "supplier_vat": "FR12345678901",
            "invoice_number": "WB-1",
        })
        pending = self.env["invoice.ocr.capture"].get_pending_captures()
        self.assertIn(capture.id, [row["id"] for row in pending])

        data = self.env["invoice.ocr.capture"].get_validation_data(capture.id)
        self.assertEqual(data["supplier_name"], "Workbench Supplier")
        self.assertTrue(data["attachment"])
        self.assertTrue(data["attachment"]["id"])

        self.env["invoice.ocr.capture"].save_validation(
            capture.id,
            {
                "supplier_name": "Corrected Supplier",
                "invoice_number": "WB-1-CORR",
                "invoice_date": "2026-03-01",
                "due_date": False,
                "amount_untaxed": 100.0,
                "amount_tax": 20.0,
                "amount_total": 120.0,
                "currency": "EUR",
            },
            [
                {"description": "Corrected line", "quantity": 2, "price_unit": 50.0},
            ],
        )
        self.assertEqual(capture.supplier_name, "Corrected Supplier")
        self.assertEqual(capture.invoice_number, "WB-1-CORR")
        self.assertEqual(str(capture.invoice_date), "2026-03-01")
        self.assertFalse(capture.due_date)
        self.assertEqual(len(capture.line_ids), 1)
        self.assertEqual(capture.line_ids.price_unit, 50.0)
        self.assertEqual(capture.amount_total, 120.0)

        capture.state = "validated"
        with self.assertRaises(ValidationError):
            self.env["invoice.ocr.capture"].save_validation(
                capture.id, {"supplier_name": "Nope"}, [])


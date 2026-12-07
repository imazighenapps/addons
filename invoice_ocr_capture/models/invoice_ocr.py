# -*- coding: utf-8 -*-
import base64
import json
import mimetypes
import re

import requests

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

EXTRACT_PROMPT = """
You are extracting data from a supplier invoice image or document.
Reply with ONLY a JSON object (no markdown, no explanation) with these keys:
{
  "supplier_name": string or null,
  "supplier_vat": string or null,
  "invoice_number": string or null,
  "invoice_date": "YYYY-MM-DD" or null,
  "due_date": "YYYY-MM-DD" or null,
  "currency_code": "EUR" style ISO code or null,
  "amount_untaxed": number or null,
  "amount_tax": number or null,
  "amount_total": number or null,
  "lines": [{"description": string, "quantity": number, "price_unit": number}]
}
Use numbers without thousand separators. If a line total is visible but not
unit price, put the line total as price_unit with quantity 1.
""".strip()


class InvoiceOcrProvider(models.Model):
    _name = "invoice.ocr.provider"
    _description = "Invoice OCR Provider Configuration"
    _order = "name"

    name = fields.Char(required=True)
    endpoint_url = fields.Char(
        required=True, default="https://api.openai.com/v1",
        help="Base URL of an OpenAI-compatible vision API, or the full "
             "chat/completions endpoint URL.")
    api_key = fields.Char(
        string="API Key", password=True,
        help="API key of the client, stored in this database only.")
    model_name = fields.Char(
        string="Model", required=True, default="gpt-4o-mini",
        help="Vision-capable model name, e.g. gpt-4o-mini.")
    is_default = fields.Boolean(default=False)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)

    def _base_url(self):
        url = (self.endpoint_url or "").rstrip("/")
        if url.endswith("/chat/completions"):
            url = url[: -len("/chat/completions")]
        return url

    def _chat_url(self):
        return self._base_url() + "/chat/completions"

    def _models_url(self):
        return self._base_url() + "/models"

    def action_test_connection(self):
        self.ensure_one()
        if not self.api_key:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "title": _("No API key"),
                    "message": _("Set an API key before testing the connection."),
                    "sticky": True,
                },
            }
        try:
            response = requests.get(
                self._models_url(),
                headers={"Authorization": "Bearer %s" % self.api_key},
                timeout=30,
            )
            ok = response.status_code == 200
            message = _("Connection OK (HTTP %s).") % response.status_code \
                if ok else _("Provider returned HTTP %s: %s") % (
                    response.status_code, (response.text or "")[:200])
        except Exception as ex:
            ok = False
            message = _("Connection failed: %s") % str(ex)[:200]
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success" if ok else "danger",
                "title": _("Provider test"),
                "message": message,
                "sticky": not ok,
            },
        }


class InvoiceOcrCapture(models.Model):
    _name = "invoice.ocr.capture"
    _description = "Invoice OCR Capture"
    _order = "create_date desc, id desc"

    name = fields.Char(
        compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    document_ids = fields.Many2many(
        "ir.attachment", string="Invoice Documents")
    state = fields.Selection(
        [("received", "Received"), ("extracted", "Extracted"),
         ("validated", "Validated"), ("rejected", "Rejected"),
         ("error", "Error")],
        default="received", required=True)
    supplier_name = fields.Char(string="Supplier Name")
    supplier_vat = fields.Char(string="Supplier VAT")
    partner_id = fields.Many2one(
        "res.partner", string="Supplier Partner")
    partner_created = fields.Boolean(default=False, copy=False)
    invoice_number = fields.Char(string="Invoice Number")
    invoice_date = fields.Date(string="Invoice Date")
    due_date = fields.Date(string="Due Date")
    invoice_currency_id = fields.Many2one(
        "res.currency", string="Invoice Currency")
    amount_untaxed = fields.Monetary(
        string="Amount (excl. Tax)", currency_field="currency_id", default=0.0)
    amount_tax = fields.Monetary(
        string="Tax Amount", currency_field="currency_id", default=0.0)
    amount_total = fields.Monetary(
        string="Total Amount", currency_field="currency_id", default=0.0)
    line_ids = fields.One2many(
        "invoice.ocr.line", "capture_id", string="Extracted Lines")
    confidence = fields.Float(string="Provider Confidence (%)", default=0.0)
    extracted_json = fields.Text(string="Provider Raw Response", readonly=True)
    error_message = fields.Text(string="Error", readonly=True)
    bill_id = fields.Many2one(
        "account.move", string="Vendor Bill", readonly=True, copy=False)
    notes = fields.Text()

    @api.depends("document_ids", "invoice_number")
    def _compute_name(self):
        for capture in self:
            label = capture.invoice_number or _("Invoice capture")
            if capture.document_ids:
                label = "%s - %s" % (label, capture.document_ids[0].name)
            capture.name = label

    @staticmethod
    def _parse_json_content(content):
        text = (content or "").strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError(_("No JSON object found in provider response."))
        return json.loads(text[start:end + 1])

    def _default_provider(self):
        return self.env["invoice.ocr.provider"].search([
            ("company_id", "=", self.company_id.id),
            ("active", "=", True),
            ("is_default", "=", True),
        ], limit=1) or self.env["invoice.ocr.provider"].search([
            ("company_id", "=", self.company_id.id),
            ("active", "=", True),
        ], limit=1)

    def _attachment_data_uri(self, attachment):
        raw = False
        if "raw" in attachment._fields:
            raw = attachment.raw
        if not raw:
            raw = attachment.datas or b""
        if hasattr(raw, "read"):
            raw = raw.read()
        if isinstance(raw, (bytes, bytearray)):
            try:
                raw_bytes = base64.b64decode(raw)
            except Exception:
                raw_bytes = bytes(raw)
        elif isinstance(raw, str):
            raw_bytes = base64.b64decode(raw)
        else:
            raw_bytes = bytes(raw or b"")
        mime = attachment.mimetype
        if not mime or mime == "application/octet-stream":
            mime = mimetypes.guess_type(attachment.name or "")[0] \
                or "image/png"
        return "data:%s;base64,%s" % (
            mime, base64.b64encode(raw_bytes).decode("ascii"))

    def _apply_extracted(self, data):
        self.ensure_one()

        def _to_date(value):
            if not value:
                return False
            try:
                return fields.Date.to_date(value)
            except Exception:
                return False

        def _to_float(value):
            try:
                return float(value) if value is not None else 0.0
            except Exception:
                return 0.0

        currency = False
        code = str(data.get("currency_code") or "").strip().upper()
        if code:
            currency = self.env["res.currency"].search(
                [("name", "=", code)], limit=1)
        self.write({
            "supplier_name": data.get("supplier_name") or self.supplier_name,
            "supplier_vat": data.get("supplier_vat") or self.supplier_vat,
            "invoice_number": data.get("invoice_number") or self.invoice_number,
            "invoice_date": _to_date(data.get("invoice_date")) or self.invoice_date,
            "due_date": _to_date(data.get("due_date")) or self.due_date,
            "invoice_currency_id": currency.id or self.invoice_currency_id.id,
            "amount_untaxed": _to_float(data.get("amount_untaxed")),
            "amount_tax": _to_float(data.get("amount_tax")),
            "amount_total": _to_float(data.get("amount_total")),
            "confidence": _to_float(data.get("confidence")),
            "state": "extracted",
            "error_message": False,
        })
        lines_data = data.get("lines") or []
        if isinstance(lines_data, list) and lines_data:
            self.line_ids.unlink()
            vals = []
            for item in lines_data:
                if not isinstance(item, dict):
                    continue
                vals.append({
                    "capture_id": self.id,
                    "description": str(item.get("description") or item.get("name") or "/"),
                    "quantity": _to_float(item.get("quantity")) or 1.0,
                    "price_unit": _to_float(
                        item.get("price_unit", item.get("unit_price"))),
                })
            if vals:
                self.env["invoice.ocr.line"].create(vals)

    def action_extract(self):
        for capture in self:
            if capture.state in ("validated", "rejected"):
                continue
            provider = capture._default_provider()
            if not provider:
                raise ValidationError(
                    _("No OCR provider configured. Create one in the "
                      "OCR Providers menu."))
            if not provider.api_key:
                raise ValidationError(
                    _("The default OCR provider '%s' has no API key.")
                    % provider.name)
            if not capture.document_ids:
                raise ValidationError(
                    _("Attach at least one invoice document before extracting."))
            attachment = capture.document_ids[0]
            payload = {
                "model": provider.model_name,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": EXTRACT_PROMPT},
                        {"type": "image_url", "image_url": {
                            "url": capture._attachment_data_uri(attachment)}},
                    ],
                }],
                "temperature": 0,
            }
            try:
                response = requests.post(
                    provider._chat_url(), json=payload, timeout=120,
                    headers={
                        "Authorization": "Bearer %s" % provider.api_key,
                        "Content-Type": "application/json",
                    })
            except Exception as ex:
                capture.write({
                    "state": "error",
                    "error_message": str(ex)[:500],
                })
                continue
            if response.status_code != 200:
                capture.write({
                    "state": "error",
                    "error_message": ("HTTP %s: %s" % (
                        response.status_code, (response.text or "")[:400])),
                })
                continue
            try:
                body = response.json()
                content = body["choices"][0]["message"]["content"]
                data = capture._parse_json_content(content)
            except Exception as ex:
                capture.write({
                    "state": "error",
                    "error_message": str(ex)[:500],
                })
                continue
            capture.extracted_json = (content or "")[:4000]
            capture._apply_extracted(data)
        return True

    def action_match_partner(self):
        for capture in self:
            partner = False
            if capture.supplier_vat:
                partner = self.env["res.partner"].search([
                    ("vat", "=", capture.supplier_vat),
                ], limit=1)
            if not partner and capture.supplier_name:
                partner = self.env["res.partner"].search([
                    ("name", "=", capture.supplier_name),
                ], limit=1)
            if partner:
                capture.write({
                    "partner_id": partner.id, "partner_created": False})
            elif capture.supplier_name:
                partner = self.env["res.partner"].create({
                    "name": capture.supplier_name,
                    "vat": capture.supplier_vat or False,
                    "is_company": True,
                })
                capture.write({
                    "partner_id": partner.id, "partner_created": True})
            else:
                raise ValidationError(
                    _("No supplier name extracted. Fill the supplier name "
                      "before matching a partner."))
        return True

    def _find_tax_by_amounts(self):
        if not self.amount_untaxed or not self.amount_tax:
            return self.env["account.tax"]
        rate = self.amount_tax * 100.0 / self.amount_untaxed
        taxes = self.env["account.tax"].search([
            ("type_tax_use", "=", "purchase"),
            ("company_id", "=", self.company_id.id),
        ])
        for tax in taxes:
            if abs(tax.amount - rate) < 0.5:
                return tax
        return self.env["account.tax"]

    def action_create_bill(self):
        for capture in self:
            if capture.bill_id:
                raise ValidationError(
                    _("A vendor bill has already been created for this capture."))
            if capture.state != "extracted":
                raise ValidationError(
                    _("Extract and review the data before creating the bill."))
            if not capture.partner_id:
                capture.action_match_partner()
            partner = capture.partner_id
            if capture.invoice_number:
                duplicate = self.env["account.move"].search([
                    ("move_type", "=", "in_invoice"),
                    ("partner_id", "=", partner.id),
                    ("ref", "=", capture.invoice_number),
                    ("state", "!=", "cancel"),
                ], limit=1)
                if duplicate:
                    raise ValidationError(
                        _("A vendor bill with number %s already exists for "
                          "this supplier (%s). Possible duplicate.")
                        % (capture.invoice_number, duplicate.name))
            journal = self.env["account.journal"].search([
                ("type", "=", "purchase"),
                ("company_id", "=", capture.company_id.id),
            ], limit=1)
            if not journal:
                raise ValidationError(
                    _("No purchase journal found for this company."))
            tax = capture._find_tax_by_amounts()
            if capture.line_ids:
                lines = [(0, 0, {
                    "name": line.description,
                    "quantity": line.quantity or 1.0,
                    "price_unit": line.price_unit,
                    "tax_ids": [(6, 0, tax.ids)] if tax else False,
                }) for line in capture.line_ids]
            else:
                amount = capture.amount_untaxed or capture.amount_total
                if not amount:
                    raise ValidationError(
                        _("No amount extracted. Fill the amounts before "
                          "creating the bill."))
                lines = [(0, 0, {
                    "name": capture.supplier_name or _("Supplier invoice"),
                    "quantity": 1.0,
                    "price_unit": amount,
                    "tax_ids": [(6, 0, tax.ids)] if tax else False,
                })]
            move = self.env["account.move"].create({
                "move_type": "in_invoice",
                "partner_id": partner.id,
                "journal_id": journal.id,
                "company_id": capture.company_id.id,
                "currency_id": (capture.invoice_currency_id or capture.currency_id).id,
                "invoice_date": capture.invoice_date or fields.Date.context_today(capture),
                "invoice_date_due": capture.due_date or False,
                "ref": capture.invoice_number or False,
                "invoice_line_ids": lines,
            })
            capture.write({"bill_id": move.id, "state": "validated"})
        return True

    def action_reject(self):
        for capture in self:
            capture.state = "rejected"
        return True

    # ------------------------------------------------------------------
    # Validation workbench (OWL client action)
    # ------------------------------------------------------------------
    @api.model
    def get_pending_captures(self):
        captures = self.search(
            [("state", "in", ["received", "extracted", "error"])],
            order="create_date desc", limit=50)
        return [{
            "id": capture.id,
            "name": capture.name or _("Invoice capture"),
            "supplier": capture.supplier_name or "",
            "total": capture.amount_total,
            "currency": (capture.invoice_currency_id
                         or capture.currency_id).name or "",
            "state": capture.state,
        } for capture in captures]

    @api.model
    def get_validation_data(self, capture_id):
        capture = self.browse(int(capture_id)).exists()
        if not capture:
            return False
        attachment = capture.document_ids[:1]
        currency = capture.invoice_currency_id or capture.currency_id
        return {
            "id": capture.id,
            "name": capture.name or "",
            "state": capture.state,
            "supplier_name": capture.supplier_name or "",
            "supplier_vat": capture.supplier_vat or "",
            "partner_id": capture.partner_id.id or False,
            "partner_name": capture.partner_id.name or "",
            "partner_created": capture.partner_created,
            "invoice_number": capture.invoice_number or "",
            "invoice_date": capture.invoice_date.isoformat()
            if capture.invoice_date else "",
            "due_date": capture.due_date.isoformat()
            if capture.due_date else "",
            "amount_untaxed": capture.amount_untaxed,
            "amount_tax": capture.amount_tax,
            "amount_total": capture.amount_total,
            "currency": currency.name or "",
            "bill_id": capture.bill_id.id or False,
            "bill_name": capture.bill_id.name or "",
            "error": capture.error_message or "",
            "confidence": capture.confidence,
            "attachment": {
                "id": attachment.id,
                "name": attachment.name or "",
                "mimetype": attachment.mimetype or "",
            } if attachment else False,
            "lines": [{
                "id": line.id,
                "description": line.description or "",
                "quantity": line.quantity,
                "price_unit": line.price_unit,
            } for line in capture.line_ids],
        }

    @api.model
    def save_validation(self, capture_id, values, lines):
        capture = self.browse(int(capture_id)).exists()
        if not capture:
            return False
        if capture.state == "validated":
            raise ValidationError(
                _("This capture is already validated and cannot be edited."))
        values = values or {}
        vals = {}
        for key in ("supplier_name", "supplier_vat", "invoice_number"):
            if key in values:
                vals[key] = values[key] or False
        for key in ("invoice_date", "due_date"):
            if key in values:
                vals[key] = values[key] or False
        for key in ("amount_untaxed", "amount_tax", "amount_total"):
            if key in values:
                try:
                    vals[key] = float(values[key] or 0.0)
                except (TypeError, ValueError):
                    vals[key] = 0.0
        if values.get("currency"):
            currency = self.env["res.currency"].search(
                [("name", "=", str(values["currency"]).upper())], limit=1)
            if currency:
                vals["invoice_currency_id"] = currency.id
        capture.write(vals)
        if lines is not None:
            capture.line_ids.unlink()
            to_create = []
            for line in lines:
                description = (line.get("description") or "").strip()
                if not description:
                    continue
                to_create.append({
                    "capture_id": capture.id,
                    "description": description,
                    "quantity": float(line.get("quantity") or 1.0),
                    "price_unit": float(line.get("price_unit") or 0.0),
                })
            if to_create:
                self.env["invoice.ocr.line"].create(to_create)
        if capture.state == "error":
            capture.state = "extracted" if capture.supplier_name else "received"
        return True


class InvoiceOcrLine(models.Model):
    _name = "invoice.ocr.line"
    _description = "Extracted Invoice Line"
    _order = "capture_id, id"

    capture_id = fields.Many2one(
        "invoice.ocr.capture", required=True, ondelete="cascade")
    currency_id = fields.Many2one(
        related="capture_id.currency_id", store=True, readonly=True)
    description = fields.Char(required=True)
    quantity = fields.Float(default=1.0, required=True)
    price_unit = fields.Monetary(
        string="Unit Price", default=0.0,
        currency_field="currency_id")

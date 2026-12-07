# -*- coding: utf-8 -*-
import base64

from odoo import _, api, fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    epc_qr_payload = fields.Char(string="EPC QR Payload", compute="_compute_epc_qr_payload")
    epc_qr_iban = fields.Char(string="EPC IBAN", compute="_compute_epc_qr_payload")
    epc_qr_bic = fields.Char(string="EPC BIC", compute="_compute_epc_qr_payload")
    epc_qr_image = fields.Binary(
        string="EPC QR Image", compute="_compute_epc_qr_image")

    def _epc_clean(self, value, max_len=None):
        val = (value or "").strip()
        if max_len:
            val = val[:max_len]
        return val

    @api.depends("amount_residual", "currency_id", "partner_bank_id", "partner_bank_id.bank_bic", "name", "payment_reference", "company_id.name")
    def _compute_epc_qr_payload(self):
        for move in self:
            # acc_number renamed to account_number in Odoo 20
            iban_raw = ""
            if move.partner_bank_id:
                iban_raw = getattr(move.partner_bank_id, "acc_number", None) or getattr(move.partner_bank_id, "account_number", None) or ""
            iban = iban_raw.replace(" ", "")
            bic = (move.partner_bank_id.bank_bic or "").replace(" ", "") if move.partner_bank_id else ""
            amount = move.amount_residual if move.amount_residual else 0.0
            currency = move.currency_id.name or "EUR"
            remittance = move.payment_reference or move.name or ""
            payee = move.company_id.name or ""
            payload = ""
            if move.move_type in ("out_invoice", "out_refund") and iban and amount > 0 and currency == "EUR":
                # EPC069-12 / SCT QR payload
                lines = [
                    "BCD",          # Service Tag
                    "002",          # Version
                    "1",            # Character set (UTF-8)
                    "SCT",          # Identification
                    self._epc_clean(bic, 11),
                    self._epc_clean(payee, 70),
                    self._epc_clean(iban, 34),
                    f"EUR{amount:.2f}",
                    "",             # Purpose
                    "",             # Structured remittance
                    self._epc_clean(remittance, 140),
                    "",             # Beneficiary to originator info
                ]
                payload = "\n".join(lines)
            move.epc_qr_payload = payload
            move.epc_qr_iban = iban
            move.epc_qr_bic = bic

    @api.depends("epc_qr_payload")
    def _compute_epc_qr_image(self):
        # Render the QR code locally as SVG (no /report/barcode endpoint
        # dependency, works on every correctly installed Odoo).
        for move in self:
            image = False
            if move.epc_qr_payload:
                try:
                    from reportlab.graphics import renderSVG
                    from reportlab.graphics.barcode.qr import QrCodeWidget
                    from reportlab.graphics.shapes import Drawing

                    widget = QrCodeWidget(move.epc_qr_payload)
                    drawing = Drawing(180, 180)
                    widget.barWidth = 180
                    widget.barHeight = 180
                    drawing.add(widget)
                    svg = renderSVG.drawToString(drawing)
                    if isinstance(svg, str):
                        svg = svg.encode("utf-8")
                    image = base64.b64encode(svg)
                except Exception:
                    image = False
            move.epc_qr_image = image

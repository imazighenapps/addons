# -*- coding: utf-8 -*-
import base64
import io
from xml.sax.saxutils import escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    facturx_state = fields.Selection(
        [
            ("none", "Not generated"),
            ("missing", "Missing data"),
            ("generated", "Generated"),
        ],
        string="Factur-X Status",
        default="none",
        copy=False,
        tracking=False,
    )
    facturx_attachment_id = fields.Many2one(
        "ir.attachment", string="Factur-X XML", copy=False, readonly=True
    )
    facturx_missing_fields = fields.Char(
        string="Factur-X Missing Fields", copy=False, readonly=True
    )

    def _facturx_missing(self):
        self.ensure_one()
        missing = []
        partner = self.partner_id
        company = self.company_id
        if not partner.name:
            missing.append(_("Customer name"))
        if not (partner.street or partner.street2):
            missing.append(_("Customer address"))
        if not partner.zip:
            missing.append(_("Customer ZIP"))
        if not partner.city:
            missing.append(_("Customer city"))
        if not partner.country_id:
            missing.append(_("Customer country"))
        if not company.name:
            missing.append(_("Company name"))
        if not company.vat:
            missing.append(_("Company VAT"))
        if not (company.street or company.street2):
            missing.append(_("Company address"))
        if not company.zip:
            missing.append(_("Company ZIP"))
        if not company.city:
            missing.append(_("Company city"))
        if not company.country_id:
            missing.append(_("Company country"))
        if not self.invoice_date:
            missing.append(_("Invoice date"))
        if not self.name or self.name == "/":
            missing.append(_("Invoice number"))
        if not self.currency_id:
            missing.append(_("Currency"))
        if not self.invoice_line_ids:
            missing.append(_("Invoice lines"))
        return missing

    def _facturx_xml(self):
        self.ensure_one()
        partner = self.partner_id
        company = self.company_id
        currency = self.currency_id.name or "EUR"
        inv_number = escape(self.name or "")
        issue_date = (self.invoice_date or fields.Date.context_today(self)).strftime("%Y%m%d")
        due_date = (self.invoice_date_due or self.invoice_date or fields.Date.context_today(self)).strftime("%Y%m%d")

        def tag(name, value):
            return f"<{name}>{escape(str(value or ''))}</{name}>"

        def party(block, p, vat=None):
            lines = [f"<{block}>"]
            if vat:
                lines.append(f"<ram:SpecifiedTaxRegistration><ram:ID schemeID='VA'>{escape(vat)}</ram:ID></ram:SpecifiedTaxRegistration>")
            lines.append(f"<ram:Name>{escape(p.name or '')}</ram:Name>")
            lines.append("<ram:PostalTradeAddress>")
            lines.append(tag("ram:PostcodeCode", p.zip or ""))
            lines.append(tag("ram:LineOne", (p.street or p.street2 or "")))
            lines.append(tag("ram:CityName", p.city or ""))
            lines.append(tag("ram:CountryID", p.country_id.code or ""))
            lines.append("</ram:PostalTradeAddress>")
            lines.append(f"</{block}>")
            return "\n".join(lines)

        lines_xml = []
        for idx, line in enumerate(self.invoice_line_ids.filtered(lambda l: not l.display_type), start=1):
            name = escape(line.name or line.product_id.display_name or "Line")
            qty = line.quantity or 0.0
            price = line.price_unit or 0.0
            ltotal = line.price_subtotal or 0.0
            tax_rate = (line.tax_ids[:1].amount if line.tax_ids else 0.0)
            lines_xml.append(f"""<ram:IncludedSupplyChainTradeLineItem>
  <ram:AssociatedDocumentLineDocument><ram:LineID>{idx}</ram:LineID></ram:AssociatedDocumentLineDocument>
  <ram:SpecifiedTradeProduct><ram:Name>{name}</ram:Name></ram:SpecifiedTradeProduct>
  <ram:SpecifiedLineTradeAgreement>
    <ram:NetPriceProductTradePrice><ram:ChargeAmount>{price:.2f}</ram:ChargeAmount></ram:NetPriceProductTradePrice>
  </ram:SpecifiedLineTradeAgreement>
  <ram:SpecifiedLineTradeDelivery><ram:BilledQuantity unitCode='C62'>{qty:.2f}</ram:BilledQuantity></ram:SpecifiedLineTradeDelivery>
  <ram:SpecifiedLineTradeSettlement>
    <ram:ApplicableTradeTax><ram:TypeCode>VAT</ram:TypeCode><ram:CategoryCode>S</ram:CategoryCode><ram:RateApplicablePercent>{tax_rate:.2f}</ram:RateApplicablePercent></ram:ApplicableTradeTax>
    <ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>{ltotal:.2f}</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation>
  </ram:SpecifiedLineTradeSettlement>
</ram:IncludedSupplyChainTradeLineItem>""")

        tax_basis = self.amount_untaxed or 0.0
        tax_total = self.amount_tax or 0.0
        grand_total = self.amount_total or 0.0
        due_total = self.amount_residual or 0.0
        # group taxes
        tax_nodes = []
        for tax in self.line_ids.filtered(lambda l: l.tax_line_id):
            tax_nodes.append(f"""<ram:ApplicableTradeTax>
  <ram:CalculatedAmount>{abs(tax.balance):.2f}</ram:CalculatedAmount>
  <ram:TypeCode>VAT</ram:TypeCode>
  <ram:BasisAmount>{tax.tax_base_amount:.2f}</ram:BasisAmount>
  <ram:CategoryCode>S</ram:CategoryCode>
  <ram:RateApplicablePercent>{tax.tax_line_id.amount:.2f}</ram:RateApplicablePercent>
</ram:ApplicableTradeTax>""")
        if not tax_nodes:
            tax_nodes.append(f"""<ram:ApplicableTradeTax>
  <ram:CalculatedAmount>{tax_total:.2f}</ram:CalculatedAmount>
  <ram:TypeCode>VAT</ram:TypeCode>
  <ram:BasisAmount>{tax_basis:.2f}</ram:BasisAmount>
  <ram:CategoryCode>S</ram:CategoryCode>
  <ram:RateApplicablePercent>0.00</ram:RateApplicablePercent>
</ram:ApplicableTradeTax>""")

        xml = f"""<?xml version='1.0' encoding='UTF-8'?>
<rsm:CrossIndustryInvoice xmlns:rsm='urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100'
 xmlns:ram='urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100'
 xmlns:udt='urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100'>
  <rsm:ExchangedDocumentContext>
    <ram:GuidelineSpecifiedDocumentContextParameter><ram:ID>urn:cen.eu:en16931:2017</ram:ID></ram:GuidelineSpecifiedDocumentContextParameter>
  </rsm:ExchangedDocumentContext>
  <rsm:ExchangedDocument>
    <ram:ID>{inv_number}</ram:ID>
    <ram:TypeCode>380</ram:TypeCode>
    <ram:IssueDateTime><udt:DateTimeString format='102'>{issue_date}</udt:DateTimeString></ram:IssueDateTime>
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
    {''.join(lines_xml)}
    <ram:ApplicableHeaderTradeAgreement>
      {party('ram:SellerTradeParty', company, vat=company.vat)}
      {party('ram:BuyerTradeParty', partner, vat=partner.vat)}
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeDelivery/>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:InvoiceCurrencyCode>{currency}</ram:InvoiceCurrencyCode>
      {''.join(tax_nodes)}
      <ram:SpecifiedTradePaymentTerms><ram:DueDateDateTime><udt:DateTimeString format='102'>{due_date}</udt:DateTimeString></ram:DueDateDateTime></ram:SpecifiedTradePaymentTerms>
      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:LineTotalAmount>{tax_basis:.2f}</ram:LineTotalAmount>
        <ram:TaxBasisTotalAmount>{tax_basis:.2f}</ram:TaxBasisTotalAmount>
        <ram:TaxTotalAmount currencyID='{currency}'>{tax_total:.2f}</ram:TaxTotalAmount>
        <ram:GrandTotalAmount>{grand_total:.2f}</ram:GrandTotalAmount>
        <ram:DuePayableAmount>{due_total:.2f}</ram:DuePayableAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>"""
        return xml

    def _facturx_hybrid_pdf(self, xml_bytes):
        """Best-effort hybrid Factur-X PDF: invoice PDF with the XML
        embedded as an attachment. Returns False when the PDF library
        or the invoice report is unavailable."""
        self.ensure_one()
        try:
            pdf_content, _fmt = self.env["ir.actions.report"]._render_qweb_pdf(
                "account.account_invoices", [self.id])
        except Exception:
            return False
        try:
            try:
                from pypdf import PdfReader, PdfWriter
            except ImportError:
                from PyPDF2 import PdfReader, PdfWriter
            reader = PdfReader(io.BytesIO(pdf_content))
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            if not hasattr(writer, "add_attachment"):
                return False
            writer.add_attachment("facturx.xml", xml_bytes)
            out = io.BytesIO()
            writer.write(out)
            return out.getvalue()
        except Exception:
            return False

    def action_generate_facturx(self):
        notifications = []
        for move in self:
            if move.move_type not in ("out_invoice", "out_refund"):
                raise UserError(_("Factur-X generation is available only for customer invoices and refunds."))
            if move.state != "posted":
                raise UserError(_("Please post the invoice before generating Factur-X XML."))
            missing = move._facturx_missing()
            if missing:
                move.write({
                    "facturx_state": "missing",
                    "facturx_missing_fields": ", ".join(missing),
                })
                notifications.append("%s: %s" % (
                    move.name or _("Invoice"), ", ".join(missing)))
                continue
            xml = move._facturx_xml()
            fname = (move.name or "invoice").replace("/", "-") + "_facturx.xml"
            attachment = self.env["ir.attachment"].create({
                "name": fname,
                "type": "binary",
                "datas": base64.b64encode(xml.encode("utf-8")),
                "res_model": move._name,
                "res_id": move.id,
                "mimetype": "application/xml",
            })
            move.write({
                "facturx_state": "generated",
                "facturx_missing_fields": False,
                "facturx_attachment_id": attachment.id,
            })
            hybrid = move._facturx_hybrid_pdf(xml.encode("utf-8"))
            if hybrid:
                self.env["ir.attachment"].create({
                    "name": fname.replace("_facturx.xml", "_facturx.pdf"),
                    "type": "binary",
                    "datas": base64.b64encode(hybrid),
                    "res_model": move._name,
                    "res_id": move.id,
                    "mimetype": "application/pdf",
                })
        if notifications:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "title": _("Missing data for Factur-X"),
                    "message": "\n".join(notifications),
                    "sticky": True,
                },
            }
        return True

    def action_download_facturx(self):
        self.ensure_one()
        if not self.facturx_attachment_id:
            raise UserError(_("No Factur-X XML generated yet."))
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self.facturx_attachment_id.id}?download=true",
            "target": "self",
        }

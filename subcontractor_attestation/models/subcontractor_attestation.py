# -*- coding: utf-8 -*-
from datetime import timedelta
from xml.sax.saxutils import escape as html_escape

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

DOC_TYPES = [
    ("urssaf", "URSSAF Vigilance Certificate"),
    ("tax", "Tax Certificate"),
    ("decennial", "Decennial Insurance"),
    ("rc", "Professional Liability Insurance"),
    ("qualification", "Qualification / Certification"),
    ("other", "Other"),
]
DOC_TYPE_LABELS = dict(DOC_TYPES)


class Subcontractor(models.Model):
    _name = "subcontractor.subcontractor"
    _description = "Subcontractor"
    _order = "partner_id"

    partner_id = fields.Many2one(
        "res.partner", string="Subcontractor Company", required=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    active = fields.Boolean(default=True)
    require_urssaf = fields.Boolean(
        string="Require URSSAF Certificate", default=True)
    require_tax = fields.Boolean(
        string="Require Tax Certificate", default=True)
    require_decennial = fields.Boolean(
        string="Require Decennial Insurance", default=True)
    require_rc = fields.Boolean(
        string="Require Professional Liability Insurance", default=False)
    attestation_ids = fields.One2many(
        "subcontractor.attestation", "subcontractor_id",
        string="Attestations")
    attestation_count = fields.Integer(
        string="Attestations Count", compute="_compute_count")
    status = fields.Selection(
        [("compliant", "Compliant"), ("expired", "Expired Document"),
         ("missing", "Missing Document")],
        string="Compliance Status", compute="_compute_status", store=True)
    notes = fields.Text()

    @api.depends("attestation_ids")
    def _compute_count(self):
        for subcontractor in self:
            subcontractor.attestation_count = len(subcontractor.attestation_ids)

    def _required_types(self):
        types = []
        if self.require_urssaf:
            types.append("urssaf")
        if self.require_tax:
            types.append("tax")
        if self.require_decennial:
            types.append("decennial")
        if self.require_rc:
            types.append("rc")
        return types

    def _missing_expired(self):
        today = fields.Date.context_today(self)
        missing, expired = [], []
        for doc_type in self._required_types():
            atts = self.attestation_ids.filtered(
                lambda a: a.doc_type == doc_type)
            if not atts:
                missing.append(DOC_TYPE_LABELS.get(doc_type, doc_type))
            elif not atts.filtered(
                    lambda a: a.expiry_date and a.expiry_date >= today):
                expired.append(DOC_TYPE_LABELS.get(doc_type, doc_type))
        return missing, expired

    @api.depends("attestation_ids.doc_type", "attestation_ids.expiry_date",
                 "require_urssaf", "require_tax", "require_decennial",
                 "require_rc")
    def _compute_status(self):
        for subcontractor in self:
            missing, expired = subcontractor._missing_expired()
            if missing:
                subcontractor.status = "missing"
            elif expired:
                subcontractor.status = "expired"
            else:
                subcontractor.status = "compliant"

    def action_check_compliance(self):
        self.ensure_one()
        missing, expired = self._missing_expired()
        if missing or expired:
            parts = []
            if missing:
                parts.append(_("Missing: %s") % ", ".join(missing))
            if expired:
                parts.append(_("Expired: %s") % ", ".join(expired))
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "title": _("Documents not compliant"),
                    "message": "\n".join(parts),
                    "sticky": True,
                },
            }
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "title": _("Compliant subcontractor"),
                "message": _("All required documents are valid for %s.")
                % self.partner_id.display_name,
            },
        }


class SubcontractorAttestation(models.Model):
    _name = "subcontractor.attestation"
    _description = "Subcontractor Attestation"
    _order = "expiry_date, id"

    subcontractor_id = fields.Many2one(
        "subcontractor.subcontractor", required=True, ondelete="cascade")
    partner_id = fields.Many2one(
        related="subcontractor_id.partner_id", store=True, readonly=True)
    company_id = fields.Many2one(
        related="subcontractor_id.company_id", store=True, readonly=True)
    doc_type = fields.Selection(
        DOC_TYPES, string="Document Type", required=True)
    name = fields.Char(
        string="Document Title / Number", required=True)
    issuer = fields.Char(string="Issuing Body")
    issue_date = fields.Date(string="Issue Date")
    expiry_date = fields.Date(string="Expiry Date", required=True)
    state = fields.Selection(
        [("valid", "Valid"), ("expired", "Expired")],
        string="State", compute="_compute_state", store=True)
    days_until_expiry = fields.Integer(
        string="Days Until Expiry", compute="_compute_days")
    document_ids = fields.Many2many(
        "ir.attachment", string="Documents")
    expiry_reminded_date = fields.Date(
        string="Expiry Reminder Sent", readonly=True, copy=False)
    notes = fields.Text()

    @api.depends("expiry_date")
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for attestation in self:
            attestation.state = "valid" if not attestation.expiry_date \
                or attestation.expiry_date >= today else "expired"

    @api.depends("expiry_date")
    def _compute_days(self):
        today = fields.Date.context_today(self)
        for attestation in self:
            attestation.days_until_expiry = (
                attestation.expiry_date - today).days \
                if attestation.expiry_date else False

    @api.constrains("issue_date", "expiry_date")
    def _check_dates(self):
        for attestation in self:
            if (attestation.issue_date and attestation.expiry_date
                    and attestation.expiry_date < attestation.issue_date):
                raise ValidationError(
                    _("Expiry date must be after issue date."))

    @api.model
    def _cron_refresh_states(self):
        today = fields.Date.context_today(self)
        attestations = self.search([])
        for attestation in attestations:
            expected = "valid" if not attestation.expiry_date \
                or attestation.expiry_date >= today else "expired"
            if attestation.state != expected:
                attestation.invalidate_recordset(["state"])
                attestation.state = expected
        return True

    @api.model
    def action_send_expiry_alerts(self):
        today = fields.Date.context_today(self)
        attestations = self.search([
            ("expiry_date", ">=", today),
            ("expiry_date", "<=", today + timedelta(days=30)),
        ])
        for attestation in attestations:
            if attestation.expiry_reminded_date == today:
                continue
            partner = attestation.partner_id
            if not partner or not partner.email:
                continue
            doc_label = _(DOC_TYPE_LABELS.get(
                attestation.doc_type, attestation.doc_type))
            self.env["mail.mail"].create({
                "subject": _("Document expiry reminder: %s expires on %s")
                % (doc_label, attestation.expiry_date),
                "email_to": partner.email,
                "body_html": _(
                    "<p>Dear %s,</p>"
                    "<p>Your document <strong>%s</strong> (%s) expires on %s "
                    "(%s day(s) left).</p>"
                    "<p>Please send us an updated certificate before this date "
                    "to keep your subcontractor file compliant.</p>"
                ) % (
                    html_escape(partner.display_name),
                    html_escape(attestation.name),
                    html_escape(doc_label),
                    attestation.expiry_date,
                    attestation.days_until_expiry,
                ),
                "auto_delete": True,
            })
            attestation.expiry_reminded_date = today
        return True


class BtpSituation(models.Model):
    _inherit = "btp.situation"

    subcontractor_id = fields.Many2one(
        "subcontractor.subcontractor", string="Subcontractor",
        help="Subcontractor who performed part of this work. "
             "Progress billings cannot be validated or invoiced while "
             "his required documents are missing or expired.")

    def _check_subcontractor_compliance(self):
        for situation in self:
            subcontractor = situation.subcontractor_id
            if not subcontractor:
                continue
            missing, expired = subcontractor._missing_expired()
            problems = []
            if missing:
                problems.append(_("Missing: %s") % ", ".join(
                    _(label) for label in missing))
            if expired:
                problems.append(_("Expired: %s") % ", ".join(
                    _(label) for label in expired))
            if problems:
                raise ValidationError(
                    _("Cannot process this progress billing: subcontractor "
                      "documents are not compliant (%s).")
                    % "; ".join(problems))

    def action_validate(self):
        self._check_subcontractor_compliance()
        return super().action_validate()

    def action_create_invoice(self):
        self._check_subcontractor_compliance()
        return super().action_create_invoice()

# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PrintSite(models.Model):
    _name = "print.site"
    _description = "Print Site"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "code, name"

    name = fields.Char(string=_("Site Name"), required=True, tracking=True)
    code = fields.Char(string=_("Site Code"), required=True, tracking=True,
                       help=_("Short code, unique per company (e.g. CAB001)."))
    partner_id = fields.Many2one(
        "res.partner", string=_("Billed Partner"), required=True,
        ondelete="restrict", tracking=True)
    contact_partner_id = fields.Many2one(
        "res.partner", string=_("Reading Contact"), ondelete="set null",
        help=_("Partner contacted for meter readings. "
               "Falls back to the billed partner when empty."))
    contact_email = fields.Char(
        string=_("Contact Email"), compute="_compute_contact", store=False,
        help=_("Target of the scheduled reading reminders."))
    contact_phone = fields.Char(
        string=_("Contact Phone"), compute="_compute_contact", store=False)
    zone = fields.Char(string=_("Zone / Round"),
                       help=_("Technician round, e.g. 'Round A - Tuesday'."))
    notes = fields.Text(string=_("Notes"))
    device_ids = fields.One2many("print.device", "site_id",
                                 string=_("Devices"))
    contract_ids = fields.One2many("print.contract", "site_id",
                                   string=_("Contracts"))
    billing_period_ids = fields.One2many(
        "print.billing.period", "site_id", string=_("Billing Periods"))
    device_count = fields.Integer(
        string=_("Device Count"), compute="_compute_device_count", store=True)
    has_incomplete_period = fields.Boolean(
        string=_("Has Incomplete Period"), compute="_compute_incomplete",
        store=True)
    company_id = fields.Many2one(
        "res.company", string=_("Company"), required=True,
        default=lambda self: self.env.company, index=True)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("print_site_code_company_unique",
         "UNIQUE(code, company_id)",
         _("A site with this code already exists in this company.")),
    ]

    @api.constrains("code", "company_id")
    def _check_code_unique(self):
        for site in self:
            if not site.code:
                continue
            others = self.search([
                ("code", "=", site.code),
                ("company_id", "=", site.company_id.id),
                ("id", "!=", site.id),
            ], limit=1)
            if others:
                raise ValidationError(_(
                    "A site with code %s already exists in this company.")
                    % site.code)

    @api.depends("contact_partner_id.email", "partner_id.email",
                 "contact_partner_id.phone", "partner_id.phone")
    def _compute_contact(self):
        for site in self:
            contact = site.contact_partner_id
            site.contact_email = (contact.email if contact else False) or \
                (site.partner_id.email or False)
            site.contact_phone = (contact.phone if contact else False) or \
                (site.partner_id.phone or False)

    @api.depends("device_ids")
    def _compute_device_count(self):
        for site in self:
            site.device_count = len(site.device_ids)

    @api.depends("billing_period_ids.state")
    def _compute_incomplete(self):
        for site in self:
            site.has_incomplete_period = any(
                period.state == "incomplete"
                for period in site.billing_period_ids)

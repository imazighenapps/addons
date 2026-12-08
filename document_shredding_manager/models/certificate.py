# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ShredCertificate(models.Model):
    _name = "shred.certificate"
    _description = "Destruction Certificate"
    _order = "date desc, id desc"

    name = fields.Char(
        string="Certificate Ref", default=lambda self: _("New"),
        copy=False, readonly=True, index=True)
    batch_id = fields.Many2one(
        "shred.destruction.batch", string="Destruction Batch",
        required=True, ondelete="restrict", check_company=True)
    partner_id = fields.Many2one(
        "res.partner", string="Client", required=True,
        ondelete="restrict", check_company=True)
    date = fields.Date(
        string="Date", required=True,
        default=lambda self: fields.Date.context_today(self))
    method = fields.Char(
        string="Destruction Method", related="batch_id.method",
        store=True, readonly=True)
    collection_ids = fields.Many2many(
        "shred.collection", relation="shred_certificate_collection_rel",
        column1="certificate_id", column2="collection_id",
        string="Collections")
    state = fields.Selection(
        [("draft", "Draft"), ("issued", "Issued")],
        string="State", default="draft", required=True,
        copy=False, tracking=True, index=True)
    company_id = fields.Many2one(
        "res.company", related="batch_id.company_id",
        store=True, readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("shred.certificate")
                    or _("New"))
        return super().create(vals_list)

    def action_issue(self):
        for certificate in self:
            if certificate.state != "draft":
                raise UserError(_(
                    "Only a draft certificate can be issued."))
            blocked = certificate.collection_ids.filtered(
                lambda c: c.seal_mismatch and not c.exception_resolved)
            if blocked:
                raise UserError(_(
                    "Certificate %s cannot be issued: collection %s has "
                    "an unresolved seal mismatch.") % (
                        certificate.name, blocked[0].name))
            certificate.state = "issued"
        return True

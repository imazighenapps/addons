# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ShredDestructionBatch(models.Model):
    _name = "shred.destruction.batch"
    _description = "Destruction Batch"
    _order = "date desc, id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Batch Ref", default=lambda self: _("New"),
        copy=False, readonly=True, index=True)
    date = fields.Date(
        string="Date", required=True,
        default=lambda self: fields.Date.context_today(self), tracking=True)
    method = fields.Char(
        string="Destruction Method", required=True,
        help="Free text recorded by the operator for this batch.")
    operator_id = fields.Many2one(
        "res.users", string="Operator",
        default=lambda self: self.env.user, ondelete="set null",
        domain="[('share', '=', False)]", check_company=True)
    state = fields.Selection(
        [("draft", "Draft"), ("destroyed", "Destroyed")],
        string="State", default="draft", required=True,
        copy=False, tracking=True, index=True)
    collection_ids = fields.Many2many(
        "shred.collection", relation="shred_batch_collection_rel",
        column1="batch_id", column2="collection_id",
        string="Collections")
    notes = fields.Text(string="Notes")
    sla_alert_sent = fields.Boolean(
        string="SLA Alert Sent", default=False, readonly=True, copy=False)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        index=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code(
                        "shred.destruction.batch")
                    or _("New"))
        return super().create(vals_list)

    def action_destroy(self):
        for batch in self:
            if batch.state != "draft":
                raise UserError(_("Only a draft batch can be destroyed."))
        collections = self.mapped("collection_ids")
        collections.filtered(
            lambda c: c.status != "cancelled").write(
                {"status": "destroyed"})
        collections.mapped("line_ids.container_id").write(
            {"status": "destroyed"})
        self.write({"state": "destroyed"})
        return True

    def action_generate_certificates(self):
        """Create one draft certificate per client of this batch.

        Collections are grouped by the client (partner) of their
        service point. Idempotent: a partner that already has a
        certificate for this batch is skipped.
        """
        certificate_model = self.env["shred.certificate"]
        for batch in self:
            by_partner = {}
            for collection in batch.collection_ids:
                partner = collection.service_point_id.partner_id
                by_partner.setdefault(partner, collection[:0])
                by_partner[partner] |= collection
            for partner, collections in by_partner.items():
                existing = certificate_model.search([
                    ("batch_id", "=", batch.id),
                    ("partner_id", "=", partner.id),
                ], limit=1)
                if existing:
                    continue
                certificate_model.create({
                    "batch_id": batch.id,
                    "partner_id": partner.id,
                    "date": batch.date or fields.Date.context_today(batch),
                    "collection_ids": [fields.Command.set(collections.ids)],
                })
        return True

    # ------------------------------------------------------------------
    # SLA alerts (daily cron)
    # ------------------------------------------------------------------
    @api.model
    def cron_sla_alerts(self):
        """Flag draft batches holding received collections for > 5 days.

        A batch is flagged when its oldest received collection has a
        scheduled date before today - 5 days. The operator (when an
        email is known) receives a mail.mail alert. mail.mail has no
        company_id field in Odoo 18: never set one here.
        """
        today = fields.Date.context_today(self)
        threshold = today - timedelta(days=5)
        batches = self.search([
            ("state", "=", "draft"),
            ("sla_alert_sent", "=", False),
        ])
        for batch in batches:
            overdue = batch.collection_ids.filtered(
                lambda c: c.status == "received"
                and c.scheduled_date and c.scheduled_date < threshold)
            if not overdue:
                continue
            oldest = overdue.sorted("scheduled_date")[0]
            batch.write({"sla_alert_sent": True})
            operator_email = (
                batch.operator_id.partner_id.email
                if batch.operator_id else False)
            if operator_email:
                self.env["mail.mail"].create({
                    "subject": _(
                        "Destruction SLA alert for batch %s") % batch.name,
                    "body_html": _(
                        "<p>Batch %s still holds collections received "
                        "at the depot since %s. Please schedule the "
                        "destruction.</p>") % (
                            batch.name, oldest.scheduled_date),
                    "email_to": operator_email,
                    "model": "shred.destruction.batch",
                    "res_id": batch.id,
                })
        return True

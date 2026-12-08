# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

PROJECT_STATES = [
    ("draft", "Quote"),
    ("confirmed", "Contract signed"),
    ("in_progress", "Under construction"),
    ("commissioned", "Commissioned"),
    ("handed_over", "Handed over"),
    ("invoiced", "Invoiced"),
    ("cancelled", "Cancelled"),
]


class PoolProject(models.Model):
    _name = "pool.project"
    _description = "Pool Construction Project"
    _order = "date_start desc, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(
        default=lambda self: _("New"), copy=False, readonly=True, index=True)
    project_title = fields.Char(string="Project title")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    state = fields.Selection(
        PROJECT_STATES, default="draft", required=True, tracking=True)

    customer_id = fields.Many2one(
        "res.partner", string="Customer", required=True,
        domain="[('customer_rank', '>', 0)]", tracking=True)
    site_address = fields.Char(string="Construction site address", required=True)
    pool_type = fields.Selection(
        [("in_ground", "In-ground concrete"), ("fiberglass", "Fiberglass shell"),
         ("vinyl", "Vinyl liner"), ("above_ground", "Above-ground"),
         ("indoor", "Indoor pool")],
        default="in_ground", required=True)
    length_m = fields.Float(string="Length (m)")
    width_m = fields.Float(string="Width (m)")
    depth_avg_m = fields.Float(string="Average depth (m)")
    volume_m3 = fields.Float(
        compute="_compute_volume", store=True, string="Volume (m³)")
    heated = fields.Boolean(string="Heated")
    salt_system = fields.Boolean(string="Salt water system")

    date_start = fields.Date(
        string="Planned start",
        default=lambda self: fields.Date.context_today(self) + timedelta(days=14))
    handover_planned = fields.Date(string="Planned handover")
    warranty_months = fields.Integer(string="Warranty (months)", default=24)
    warranty_expiry = fields.Date(string="Warranty expiry", readonly=True)
    warranty_reminder_sent = fields.Boolean(readonly=True, copy=False)

    stage_ids = fields.One2many(
        "pool.stage.line", "project_id", string="Construction stages")
    stages_progress = fields.Float(
        compute="_compute_progress", string="Stages done (%)")
    line_ids = fields.One2many(
        "pool.project.line", "project_id", string="Quote lines")
    milestone_ids = fields.One2many(
        "pool.milestone", "project_id", string="Payment schedule")

    amount_lines = fields.Monetary(
        compute="_compute_amounts", store=True, string="Lines total")
    amount_tax = fields.Monetary(
        compute="_compute_amounts", store=True, string="Taxes")
    amount_total = fields.Monetary(
        compute="_compute_amounts", store=True, string="Total")
    amount_paid = fields.Monetary(
        compute="_compute_paid", store=True, string="Paid by milestones")

    # Commissioning readings
    ph_level = fields.Float(string="pH at commissioning")
    chlorine_level = fields.Float(string="Chlorine at commissioning (mg/L)")
    alkalinity = fields.Float(string="Alkalinity at commissioning (ppm)")
    commissioning_date = fields.Date(string="Commissioning date", readonly=True)

    pool_id = fields.Many2one(
        "pool.pool", string="Built pool", readonly=True, copy=False)
    invoice_id = fields.Many2one(
        "account.move", string="Invoice", readonly=True, copy=False)
    invoice_count = fields.Integer(compute="_compute_invoice_count")

    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "pool.project") or _("New")
        return super().create(vals_list)

    @api.depends("length_m", "width_m", "depth_avg_m")
    def _compute_volume(self):
        for project in self:
            project.volume_m3 = (
                (project.length_m or 0.0) * (project.width_m or 0.0)
                * (project.depth_avg_m or 0.0))

    @api.depends("stage_ids.done")
    def _compute_progress(self):
        for project in self:
            stages = project.stage_ids
            project.stages_progress = (
                100.0 * len(stages.filtered(lambda s: s.done)) / len(stages)
                if stages else 0.0)

    @api.depends("line_ids.price_subtotal", "line_ids.price_tax")
    def _compute_amounts(self):
        for project in self:
            project.amount_lines = sum(
                project.line_ids.mapped("price_subtotal"))
            project.amount_tax = sum(project.line_ids.mapped("price_tax"))
            project.amount_total = project.amount_lines + project.amount_tax

    @api.depends("milestone_ids.amount", "milestone_ids.paid")
    def _compute_paid(self):
        for project in self:
            project.amount_paid = sum(project.milestone_ids.filtered(
                lambda m: m.paid).mapped("amount"))

    def _compute_invoice_count(self):
        for project in self:
            project.invoice_count = 1 if project.invoice_id else 0

    @api.constrains("length_m", "width_m", "depth_avg_m")
    def _check_dimensions(self):
        for project in self:
            for value in (project.length_m, project.width_m,
                          project.depth_avg_m):
                if value is not None and value < 0:
                    raise ValidationError(_("Dimensions cannot be negative."))

    def _default_stages(self):
        return [
            ("Site survey and excavation", 0),
            ("Structure, steel and concrete shell", 20),
            ("Plumbing and electrics", 35),
            ("Waterproofing and tiling", 50),
            ("Equipment installation (pump, filter, heating)", 65),
            ("Decking and surroundings", 80),
            ("Filling, balancing and commissioning", 90),
        ]

    def _generate_stages(self):
        if self.stage_ids:
            return
        self.env["pool.stage.line"].create([{
            "project_id": self.id,
            "name": name,
            "sequence": (index + 1) * 10,
        } for index, (name, _pct) in enumerate(self._default_stages())])

    def _generate_milestones(self):
        if self.milestone_ids:
            return
        total = self.amount_total
        specs = [
            ("Deposit on signature", 30, fields.Date.context_today(self)),
            ("Structure complete", 40,
             self.date_start or fields.Date.context_today(self)),
            ("Handover balance", 30,
             self.handover_planned or fields.Date.context_today(self)),
        ]
        amounts = []
        remaining = total
        for index, (_label, pct, _due) in enumerate(specs):
            if index == len(specs) - 1:
                amounts.append(remaining)
            else:
                amount = round(total * pct / 100.0, 2)
                amounts.append(amount)
                remaining = round(remaining - amount, 2)
        for (label, _pct, due), amount in zip(specs, amounts):
            self.env["pool.milestone"].create({
                "project_id": self.id,
                "label": label,
                "due_date": due,
                "amount": amount,
            })

    def action_confirm(self):
        for project in self:
            if project.state != "draft":
                raise UserError(_("Only a quote can be confirmed."))
            if not project.line_ids:
                raise UserError(_(
                    "Add at least one quote line before confirming."))
            project._generate_stages()
            project.write({"state": "confirmed"})
            project._generate_milestones()
        return True

    def action_start_construction(self):
        for project in self:
            if project.state != "confirmed":
                raise UserError(_("Confirm the contract before starting work."))
            project._generate_stages()
            project.state = "in_progress"
        return True

    def action_commission(self):
        for project in self:
            if project.state != "in_progress":
                raise UserError(_("Start construction before commissioning."))
            pending = project.stage_ids.filtered(lambda s: not s.done)
            if pending:
                raise UserError(_(
                    "All stages must be done before commissioning. "
                    "Remaining: %s") % ", ".join(pending.mapped("name")))
            project.write({
                "state": "commissioned",
                "commissioning_date": fields.Date.context_today(project),
            })
        return True

    def action_handover(self):
        for project in self:
            if project.state != "commissioned":
                raise UserError(_("Commission the pool before handover."))
            event_date = project.commissioning_date or fields.Date.context_today(project)
            unpaid = project.milestone_ids.filtered(
                lambda m: not m.paid and m.due_date and m.due_date <= event_date)
            if unpaid:
                raise UserError(_(
                    "Payment milestones due are still unpaid: %s. "
                    "Record the payments first.") % (
                        ", ".join(unpaid.mapped("label"))))
            months = project.warranty_months or 0
            expiry = event_date + timedelta(days=30 * months) if months else False
            pool = project.pool_id
            if not pool:
                pool = self.env["pool.pool"].create({
                    "name": project.project_title or project.name,
                    "customer_id": project.customer_id.id,
                    "site_address": project.site_address,
                    "project_id": project.id,
                    "pool_type": project.pool_type,
                    "volume_m3": project.volume_m3,
                    "commissioning_date": project.commissioning_date,
                    "warranty_expiry": expiry,
                    "company_id": project.company_id.id,
                })
                project.pool_id = pool.id
            project.write({
                "state": "handed_over",
                "warranty_expiry": expiry,
            })
        return True

    def action_create_invoice(self):
        for project in self:
            if project.invoice_id:
                raise UserError(_("An invoice already exists for this project."))
            if project.state not in ("handed_over", "invoiced"):
                raise UserError(_("Hand over the pool before invoicing."))
            journal = self.env["account.journal"].search([
                ("type", "=", "sale"),
                ("company_id", "=", project.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_("No sales journal found for this company."))
            lines = [(0, 0, {
                "name": line.description,
                "quantity": line.quantity,
                "price_unit": line.price_unit,
                "discount": line.discount,
                "tax_ids": [(6, 0, line.tax_ids.ids)],
                "product_id": line.product_id.id or False,
            }) for line in project.line_ids]
            invoice = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": project.customer_id.id,
                "journal_id": journal.id,
                "company_id": project.company_id.id,
                "invoice_date": fields.Date.context_today(project),
                "invoice_origin": project.name,
                "invoice_line_ids": lines,
            })
            project.write({"invoice_id": invoice.id, "state": "invoiced"})
        return True

    def action_cancel(self):
        for project in self:
            if project.invoice_id:
                raise UserError(_("Cancel the invoice before cancelling."))
            project.state = "cancelled"
        return True

    def action_reset_draft(self):
        for project in self:
            if project.invoice_id or project.state in (
                    "in_progress", "commissioned", "handed_over"):
                raise UserError(_("This project can no longer be reset."))
            project.state = "draft"
        return True

    def action_open_invoice(self):
        self.ensure_one()
        if not self.invoice_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.invoice_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_pool(self):
        self.ensure_one()
        if not self.pool_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": "pool.pool",
            "res_id": self.pool_id.id,
            "view_mode": "form",
            "target": "current",
        }

    # ------------------------------------------------------------------
    # Reminders
    # ------------------------------------------------------------------
    @api.model
    def _send_mail(self, project, subject, body):
        partner = project.customer_id
        if not partner or not partner.email:
            return False
        return self.env["mail.mail"].create({
            "subject": subject,
            "body_html": body,
            "email_to": partner.email,
            "model": "pool.project",
            "res_id": project.id,
        }).send()

    @api.model
    def cron_milestone_reminders(self):
        today = fields.Date.context_today(self)
        horizon = today + timedelta(days=14)
        milestones = self.env["pool.milestone"].search([
            ("paid", "=", False),
            ("reminder_sent", "=", False),
            ("due_date", "!=", False),
            ("due_date", "<=", horizon),
            ("project_id.state", "in", ["confirmed", "in_progress",
                                        "commissioned", "handed_over"]),
        ])
        by_project = {}
        for milestone in milestones:
            by_project.setdefault(milestone.project_id.id, []).append(milestone)
        for project_id, project_milestones in by_project.items():
            project = self.browse(project_id)
            details = "".join(
                "<li>%s: %s (due %s)</li>" % (m.label, m.amount, m.due_date)
                for m in project_milestones)
            self._send_mail(
                project,
                _("Payment reminder for your pool project %s") % project.name,
                _("<p>Hello,</p><p>The following payments for your pool "
                  "project <b>%(title)s</b> are coming due:</p><ul>"
                  "%(details)s</ul>",
                  title=project.project_title or project.name,
                  details=details))
            self.env["pool.milestone"].browse(
                [m.id for m in project_milestones]).write(
                    {"reminder_sent": True})
        return True

    @api.model
    def cron_warranty_reminders(self):
        today = fields.Date.context_today(self)
        horizon = today + timedelta(days=30)
        projects = self.search([
            ("state", "in", ["handed_over", "invoiced"]),
            ("warranty_reminder_sent", "=", False),
            ("warranty_expiry", "!=", False),
            ("warranty_expiry", ">=", today),
            ("warranty_expiry", "<=", horizon),
        ])
        for project in projects:
            self._send_mail(
                project,
                _("Your pool warranty expires soon"),
                _("<p>Hello,</p><p>The warranty of your pool "
                  "<b>%(title)s</b> expires on <b>%(date)s</b>. "
                  "Contact us to extend your maintenance plan.</p>",
                  title=project.project_title or project.name,
                  date=project.warranty_expiry))
            project.warranty_reminder_sent = True
        return True


class PoolStageLine(models.Model):
    _name = "pool.stage.line"
    _description = "Construction Stage"
    _order = "project_id, sequence, id"

    project_id = fields.Many2one(
        "pool.project", required=True, ondelete="cascade")
    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    planned_date = fields.Date(string="Planned date")
    done = fields.Boolean(string="Done")
    done_date = fields.Date(string="Done on")
    notes = fields.Char()


class PoolProjectLine(models.Model):
    _name = "pool.project.line"
    _description = "Pool Project Quote Line"
    _order = "project_id, line_type, id"

    project_id = fields.Many2one(
        "pool.project", required=True, ondelete="cascade")
    line_type = fields.Selection(
        [("structure", "Structure"), ("tiling", "Tiling & waterproofing"),
         ("equipment", "Equipment"), ("decking", "Decking & surroundings"),
         ("extra", "Extra"), ("charge", "Charge")],
        default="structure", required=True)
    product_id = fields.Many2one("product.product", string="Product")
    description = fields.Char(required=True)
    quantity = fields.Float(default=1.0, required=True)
    price_unit = fields.Float(required=True)
    discount = fields.Float(string="Discount (%)")
    tax_ids = fields.Many2many("account.tax", string="Taxes")
    currency_id = fields.Many2one(
        related="project_id.currency_id", store=True, readonly=True)
    price_subtotal = fields.Monetary(
        compute="_compute_totals", store=True, string="Subtotal")
    price_tax = fields.Monetary(
        compute="_compute_totals", store=True, string="Taxes")

    @api.depends("quantity", "price_unit", "discount", "tax_ids")
    def _compute_totals(self):
        for line in self:
            subtotal = line.quantity * line.price_unit * (
                1 - (line.discount or 0.0) / 100.0)
            line.price_subtotal = subtotal
            line.price_tax = sum(
                subtotal * (tax.amount / 100.0) for tax in line.tax_ids
                if tax.amount_type == "percent")

    @api.onchange("product_id")
    def _onchange_product(self):
        if self.product_id:
            self.description = self.product_id.display_name
            self.price_unit = self.product_id.lst_price


class PoolMilestone(models.Model):
    _name = "pool.milestone"
    _description = "Payment Milestone"
    _order = "project_id, due_date, id"

    project_id = fields.Many2one(
        "pool.project", required=True, ondelete="cascade")
    label = fields.Char(required=True)
    due_date = fields.Date(string="Due date")
    amount = fields.Monetary(currency_field="currency_id", required=True)
    currency_id = fields.Many2one(
        related="project_id.currency_id", store=True, readonly=True)
    paid = fields.Boolean(default=False)
    paid_date = fields.Date(string="Paid on")
    reminder_sent = fields.Boolean(default=False, readonly=True, copy=False)

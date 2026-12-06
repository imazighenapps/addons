# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class EcoRequest(models.Model):
    _name = "eco.request"
    _description = "Engineering Change Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        default="/", required=True, copy=False, tracking=True,
        help="Engineering change number, generated from the ECO sequence.")
    title = fields.Char(required=True, tracking=True)
    product_tmpl_id = fields.Many2one(
        "product.template", string="Product Template", required=True,
        tracking=True)
    bom_id = fields.Many2one(
        "mrp.bom", string="Bill of Materials",
        domain="[('product_tmpl_id', '=', product_tmpl_id)]",
        help="BOM updated by this change. Leave empty to use the first BOM "
             "of the product template.")
    eco_type = fields.Selection(
        [("bom", "BOM"), ("process", "Process"), ("product", "Product")],
        default="bom", required=True, tracking=True,
        help="Scope of the change: a BOM line correction, a process "
             "adjustment or a product specification update.")
    reason = fields.Text(
        help="Why this change is needed: supplier substitution, cost "
             "review, drawing revision, production feedback...")
    state = fields.Selection(
        [("draft", "Draft"), ("review", "In Review"), ("approved",
         "Approved"), ("applied", "Applied"), ("refused", "Refused")],
        default="draft", required=True, copy=False, tracking=True,
        index=True)
    requested_by = fields.Many2one(
        "res.users", string="Requested By", tracking=True,
        default=lambda self: self.env.user)
    approver_id = fields.Many2one(
        "res.users", string="Approver", tracking=True, copy=False,
        help="User who approved, applied or refused the request.")
    date_effectivity = fields.Date(
        string="Effective Date", tracking=True,
        default=fields.Date.context_today,
        help="Date from which the change is considered effective on the "
             "shop floor.")
    line_ids = fields.One2many(
        "eco.line", "eco_id", string="Change Lines", copy=True)
    line_count = fields.Integer(
        string="Lines", compute="_compute_line_count")
    note = fields.Text()
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, required=True)

    # --- v2 Impact / Governance ---
    impact_ids = fields.One2many("eco.impact", "eco_id", string="Impact Matrix", copy=True)
    affected_object_ids = fields.One2many("eco.affected.object", "eco_id", string="Affected Objects", copy=True)
    approval_ids = fields.One2many("eco.approval", "eco_id", string="Approvals", copy=True)
    task_ids = fields.One2many("eco.task", "eco_id", string="Implementation Tasks", copy=True)
    snapshot_ids = fields.One2many("eco.snapshot", "eco_id", string="Snapshots", copy=False)
    impact_count = fields.Integer(compute="_compute_governance_counts")
    affected_count = fields.Integer(compute="_compute_governance_counts")
    approval_count = fields.Integer(compute="_compute_governance_counts")
    task_count = fields.Integer(compute="_compute_governance_counts")
    snapshot_count = fields.Integer(compute="_compute_governance_counts")
    approvals_blocked = fields.Boolean(compute="_compute_governance_counts")
    tasks_blocked = fields.Boolean(compute="_compute_governance_counts")
    impact_confirmed = fields.Boolean(compute="_compute_governance_counts")
    require_impact_confirmation = fields.Boolean(string="Require Impact Confirmation", default=True,
        help="Block approval/apply until affected objects are reviewed and confirmed/not impacted.")
    require_approval_completion = fields.Boolean(string="Require Configurable Approvals", default=True)
    require_task_completion = fields.Boolean(string="Require Task Completion Before Apply", default=False)
    risk_level = fields.Selection([
        ("low", "Low"), ("medium", "Medium"), ("high", "High"), ("critical", "Critical")
    ], compute="_compute_risk_level", store=True)

    _sql_constraints = [
        ('name_company_uniq', 'UNIQUE(name, company_id)', 'The engineering change number must be unique per company.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "eco.request") or "/"
        records = super().create(vals_list)
        for rec in records:
            rec._create_snapshot("Created")
        return records

    @api.depends("line_ids")
    def _compute_line_count(self):
        for eco in self:
            eco.line_count = len(eco.line_ids)

    @api.depends(
        "impact_ids", "affected_object_ids", "affected_object_ids.impact_status",
        "approval_ids", "approval_ids.decision", "approval_ids.required",
        "task_ids", "task_ids.state", "task_ids.verification_required",
        "snapshot_ids")
    def _compute_governance_counts(self):
        for eco in self:
            eco.impact_count = len(eco.impact_ids)
            eco.affected_count = len(eco.affected_object_ids)
            eco.approval_count = len(eco.approval_ids)
            eco.task_count = len(eco.task_ids)
            eco.snapshot_count = len(eco.snapshot_ids)
            required_approvals = eco.approval_ids.filtered(lambda a: a.required)
            eco.approvals_blocked = any(a.decision != 'approved' for a in required_approvals) if required_approvals else False
            required_tasks = eco.task_ids.filtered(lambda t: t.verification_required)
            eco.tasks_blocked = any(t.state != 'done' for t in required_tasks) if required_tasks else False
            eco.impact_confirmed = bool(eco.affected_object_ids) and all(a.impact_status in ('confirmed', 'not_impacted') for a in eco.affected_object_ids)

    @api.depends("impact_ids.risk_level")
    def _compute_risk_level(self):
        order = {"low": 1, "medium": 2, "high": 3, "critical": 4}
        rev = {v: k for k, v in order.items()}
        for eco in self:
            levels = [order.get(i.risk_level, 0) for i in eco.impact_ids]
            eco.risk_level = rev.get(max(levels), "low") if levels else "low"

    @api.constrains("bom_id", "product_tmpl_id")
    def _check_bom_template(self):
        for eco in self:
            if eco.bom_id and eco.bom_id.product_tmpl_id \
                    != eco.product_tmpl_id:
                raise ValidationError(_(
                    "The bill of materials \"%s\" does not belong to the "
                    "product template \"%s\".",
                    eco.bom_id.display_name, eco.product_tmpl_id.name))

    def write(self, vals):
        locked = self.filtered(lambda eco: eco.state == "applied")
        if any(fname in vals for fname in (
                "product_tmpl_id", "bom_id", "line_ids")) and locked:
            raise UserError(_(
                "The engineering change \"%s\" has already been applied: "
                "its target BOM and lines can no longer be changed.",
                locked[0].name))
        res = super().write(vals)
        tracked = {'state', 'title', 'bom_id', 'product_tmpl_id', 'date_effectivity'}
        if tracked.intersection(vals.keys()):
            for rec in self:
                rec._create_snapshot("Updated")
        return res

    def _create_snapshot(self, label):
        self.ensure_one()
        self.env['eco.snapshot'].sudo().create({
            'eco_id': self.id,
            'name': f"{self.name} - {label}",
            'state': self.state,
            'payload_json': self.env['eco.snapshot']._serialize(self),
            'note': label,
        })

    def action_snapshot(self):
        for rec in self:
            rec._create_snapshot("Manual Snapshot")
        return True

    def action_generate_impact_matrix(self):
        for eco in self:
            if not eco.impact_ids:
                eco.env['eco.impact'].create([
                    {'eco_id': eco.id, 'discipline': 'engineering', 'risk_level': 'medium'},
                    {'eco_id': eco.id, 'discipline': 'manufacturing', 'risk_level': 'medium'},
                    {'eco_id': eco.id, 'discipline': 'quality', 'risk_level': 'low'},
                    {'eco_id': eco.id, 'discipline': 'procurement', 'risk_level': 'low'},
                ])
            if not eco.affected_object_ids:
                bom = eco._get_bom()
                if bom:
                    eco.env['eco.affected.object'].create({
                        'eco_id': eco.id,
                        'object_type': 'bom',
                        'reference': f'mrp.bom,{bom.id}',
                        'display_name_snapshot': bom.display_name,
                        'relation_type': 'direct',
                    })
                eco.env['eco.affected.object'].create({
                    'eco_id': eco.id,
                    'object_type': 'product_tmpl',
                    'reference': f'product.template,{eco.product_tmpl_id.id}',
                    'display_name_snapshot': eco.product_tmpl_id.display_name,
                    'relation_type': 'direct',
                })
            if not eco.approval_ids:
                eco.env['eco.approval'].create([
                    {'eco_id': eco.id, 'sequence': 10, 'name': 'Engineering Approval', 'required': True,
                     'approver_group_id': self.env.ref('eco_flow_pro.group_ecoflowpro_manager', raise_if_not_found=False).id},
                    {'eco_id': eco.id, 'sequence': 20, 'name': 'Quality/Operations Approval', 'required': True,
                     'approver_group_id': self.env.ref('eco_flow_pro.group_ecoflowpro_manager', raise_if_not_found=False).id},
                ])
            if not eco.task_ids:
                eco.env['eco.task'].create([
                    {'eco_id': eco.id, 'sequence': 10, 'name': 'Validate impact analysis', 'verification_required': True},
                    {'eco_id': eco.id, 'sequence': 20, 'name': 'Update documentation / evidence', 'verification_required': True},
                ])
            eco._create_snapshot("Impact Matrix Generated")
        return True

    def _get_bom(self):
        """The BOM to update: the selected one, or the first BOM of the
        product template (lowest sequence, then oldest)."""
        self.ensure_one()
        if self.bom_id:
            return self.bom_id
        return self.env["mrp.bom"].search(
            [("product_tmpl_id", "=", self.product_tmpl_id.id)],
            order="sequence, id", limit=1)

    def _check_ready(self, submitted=False):
        for eco in self:
            if submitted and not eco.line_ids:
                raise UserError(_(
                    "Add at least one change line before submitting the "
                    "engineering change \"%s\".", eco.title))

    def _check_governance_before_approve(self):
        for eco in self:
            if eco.require_impact_confirmation and eco.affected_object_ids and not eco.impact_confirmed:
                raise UserError(_(
                    "All affected objects must be confirmed or marked not impacted before approving %s.",
                    eco.name))

    def _check_governance_before_apply(self):
        for eco in self:
            if eco.require_approval_completion and eco.approvals_blocked:
                raise UserError(_(
                    "All required approval steps must be approved before applying %s.",
                    eco.name))
            if eco.require_impact_confirmation and eco.affected_object_ids and not eco.impact_confirmed:
                raise UserError(_(
                    "Affected objects must be confirmed before applying %s.",
                    eco.name))
            if eco.require_task_completion and eco.tasks_blocked:
                raise UserError(_(
                    "Required implementation tasks must be completed before applying %s.",
                    eco.name))

    def action_submit(self):
        for eco in self:
            if eco.state != "draft":
                raise UserError(_(
                    "Only a draft engineering change can be submitted."))
            eco._check_ready(submitted=True)
            eco.state = "review"
            eco.message_post(body=_(
                "Engineering change submitted for review by %s with %s "
                "line(s).", self.env.user.name, len(eco.line_ids)))
            eco._create_snapshot("Submitted")
        return True

    def action_approve(self):
        for eco in self:
            if eco.state != "review":
                raise UserError(_(
                    "Only an engineering change under review can be "
                    "approved."))
            eco._check_governance_before_approve()
            eco.write({
                "state": "approved",
                "approver_id": self.env.user.id,
            })
            eco.message_post(body=_(
                "Engineering change approved by %s.", self.env.user.name))
            eco._create_snapshot("Approved")
        return True

    def action_refuse(self):
        for eco in self:
            if eco.state != "review":
                raise UserError(_(
                    "Only an engineering change under review can be "
                    "refused."))
            eco.write({
                "state": "refused",
                "approver_id": self.env.user.id,
            })
            eco.message_post(body=_(
                "Engineering change refused by %s.", self.env.user.name))
            eco._create_snapshot("Refused")
        return True

    def action_apply(self):
        for eco in self:
            if eco.state != "approved":
                raise UserError(_(
                    "Only an approved engineering change can be applied to "
                    "a bill of materials."))
            eco._check_governance_before_apply()
            bom = eco._get_bom()
            if not bom:
                raise UserError(_(
                    "No bill of materials found for the product template "
                    "\"%s\". Select a BOM on the change or create one "
                    "first.", eco.product_tmpl_id.name))
            changed = added = removed = 0
            for line in eco.line_ids:
                bom_line = bom.bom_line_ids.filtered(
                    lambda item: item.product_id == line.component_id)[:1]
                if line.change_type == "change":
                    if not bom_line:
                        raise UserError(_(
                            "Component \"%s\" is not in the BOM \"%s\": "
                            "use an Add change line, not a Change one.",
                            line.component_id.display_name,
                            bom.display_name))
                    bom_line.product_qty = line.new_qty
                    changed += 1
                elif line.change_type == "remove":
                    if not bom_line:
                        raise UserError(_(
                            "Component \"%s\" is not in the BOM \"%s\": "
                            "there is nothing to remove.",
                            line.component_id.display_name,
                            bom.display_name))
                    bom_line.unlink()
                    removed += 1
                elif line.change_type == "add":
                    if bom_line:
                        raise UserError(_(
                            "Component \"%s\" is already in the BOM "
                            "\"%s\": use a Change line to adjust its "
                            "quantity.", line.component_id.display_name,
                            bom.display_name))
                    self.env["mrp.bom.line"].create({
                        "bom_id": bom.id,
                        "product_id": line.component_id.id,
                        "product_qty": line.new_qty,
                    })
                    added += 1
            eco.write({
                "state": "applied",
                "approver_id": self.env.user.id,
            })
            eco.message_post(body=_(
                "BOM \"%s\" updated: %s quantity change(s), %s line(s) "
                "added, %s line(s) removed. No MO/PO were modified automatically.",
                bom.display_name, changed, added, removed))
            eco._create_snapshot("Applied")
        return True

    def action_reset(self):
        for eco in self:
            if eco.state not in ("applied", "refused"):
                raise UserError(_(
                    "Only an applied or refused engineering change can be "
                    "reset to draft."))
            eco.state = "draft"
            eco.message_post(body=_(
                "Engineering change reset to draft by %s.",
                self.env.user.name))
            eco._create_snapshot("Reset to Draft")
        return True


class EcoLine(models.Model):
    _name = "eco.line"
    _description = "Engineering Change Line"
    _order = "eco_id, sequence, id"

    eco_id = fields.Many2one(
        "eco.request", string="Engineering Change", required=True,
        ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    change_type = fields.Selection(
        [("add", "Add"), ("remove", "Remove"), ("change", "Change")],
        default="change", required=True,
        help="Add creates a new BOM line, Change updates the quantity of "
             "the existing line, Remove deletes it.")
    component_id = fields.Many2one(
        "product.product", string="Component", required=True)
    old_qty = fields.Float(
        string="Old Quantity", help="Quantity currently in the BOM, for "
             "reference on Change and Remove lines.")
    new_qty = fields.Float(
        string="New Quantity", help="Target quantity on the BOM after "
             "the change is applied.")
    note = fields.Text()

    _sql_constraints = [
        ('component_uniq', 'UNIQUE(eco_id, component_id)', 'The same component can only appear once per engineering change request.'),
    ]

    @api.constrains("change_type", "old_qty", "new_qty")
    def _check_quantities(self):
        for line in self:
            if line.old_qty < 0 or line.new_qty < 0:
                raise ValidationError(_(
                    "The quantities of the change line on component "
                    "\"%s\" cannot be negative.",
                    line.component_id.display_name))
            if line.change_type in ("add", "change") and line.new_qty <= 0:
                raise ValidationError(_(
                    "The new quantity of component \"%s\" must be greater "
                    "than zero on a %s line.",
                    line.component_id.display_name, line.change_type))

    def _check_parent_locked(self):
        for line in self:
            if line.eco_id.state == "applied":
                raise UserError(_(
                    "The engineering change \"%s\" has already been "
                    "applied: its lines can no longer be changed.",
                    line.eco_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        seen = set()
        for vals in vals_list:
            eco_id = vals.get("eco_id")
            component_id = vals.get("component_id")
            if not (eco_id and component_id):
                continue
            if (eco_id, component_id) in seen:
                raise ValidationError(_(
                    "The component %s is already changed by this "
                    "engineering change: add one change line per "
                    "component.",
                    self.env["product.product"].browse(component_id)
                    .display_name))
            seen.add((eco_id, component_id))
            duplicate = self.search_count([
                ("eco_id", "=", eco_id),
                ("component_id", "=", component_id),
            ])
            if duplicate:
                raise ValidationError(_(
                    "The component %s is already changed by this "
                    "engineering change: add one change line per "
                    "component.",
                    self.env["product.product"].browse(component_id)
                    .display_name))
        lines = super().create(vals_list)
        lines._check_parent_locked()
        return lines

    def write(self, vals):
        self._check_parent_locked()
        return super().write(vals)

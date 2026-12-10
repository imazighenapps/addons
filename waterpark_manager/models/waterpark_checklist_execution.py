# -*- coding: utf-8 -*-
import logging

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command

_logger = logging.getLogger(__name__)

def is_waterpark_manager(env):
    """Return True when the current user may act as park manager.

    In Odoo 18 ``res.users.has_group`` has no superuser shortcut (direct
    group membership only), while test/cron environments run as
    SUPERUSER_ID, which is never a member of this module's groups.
    The superuser bypasses every ACL/record rule anyway, so treating
    it as manager does not widen access for any real user.
    """
    if env.is_superuser():
        return True
    return env.user.has_group("waterpark_manager.group_waterpark_manager")

def first_manager_user(env, company):
    """First active manager user of the company, ordered by id."""
    group = env.ref("waterpark_manager.group_waterpark_manager", raise_if_not_found=False)
    if not group:
        return env.user
    group_field = (
        "group_ids" if "group_ids" in env["res.users"]._fields else "groups_id"
    )
    user = env["res.users"].search(
        [
            (group_field, "in", [group.id]),
            ("active", "=", True),
            ("company_ids", "in", [company.id]),
        ],
        order="id",
        limit=1,
    )
    return user or env.user

def schedule_activity(env, record, summary, user, deadline, note=""):
    """Create a mail.activity on record (alerts never send e-mail)."""
    activity_type = env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
    model = env["ir.model"]._get(record._name)
    return env["mail.activity"].create(
        {
            "activity_type_id": activity_type.id if activity_type else False,
            "res_model_id": model.id,
            "res_id": record.id,
            "summary": summary,
            "note": note or "",
            "date_deadline": deadline,
            "user_id": user.id,
        }
    )

class WaterparkChecklistExecution(models.Model):
    _name = "waterpark.checklist.execution"
    _description = "Waterpark Checklist Execution"
    # mail.thread is required in Odoo 18: mail.activity.create() calls
    # message_subscribe/message_notify on the linked record (spec 7.3
    # creates activities on executions). No chatter is shown in views.
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "execution_date desc, attraction_id, id"
    _check_company_auto = True

    name = fields.Char(
        string="Name", compute="_compute_name", store=True
    )
    attraction_id = fields.Many2one(
        comodel_name="waterpark.attraction",
        string="Attraction",
        required=True,
        ondelete="restrict",
        index=True,
        check_company=True,
    )
    template_id = fields.Many2one(
        comodel_name="waterpark.checklist.template",
        string="Checklist Template",
        required=True,
        ondelete="restrict",
        check_company=True,
    )
    template_name_snapshot = fields.Char(string="Template Name Snapshot", required=True)
    execution_date = fields.Date(
        string="Execution Date",
        required=True,
        default=lambda self: fields.Date.context_today(self),
        index=True,
    )
    state = fields.Selection(
        string="State",
        selection=[
            ("draft", "To Do"),
            ("done", "Done Conforming"),
            ("blocked", "Done Blocking"),
            ("closed", "Closed Motivated"),
        ],
        required=True,
        default="draft",
        index=True,
    )
    executor_id = fields.Many2one(
        comodel_name="res.users",
        string="Executor",
        ondelete="set null",
        readonly=True,
    )
    completed_at = fields.Datetime(
        string="Completed At", readonly=True
    )
    closure_reason_code = fields.Selection(
        string="Closure Reason Code",
        selection=[
            ("weather", "Weather"),
            ("maintenance", "Maintenance"),
            ("incident", "Incident"),
            ("staffing", "Staffing"),
            ("water_quality", "Water Quality"),
            ("other", "Other"),
        ],
    )
    closure_reason = fields.Text(string="Closure Reason")
    notes = fields.Text(string="Notes")
    line_ids = fields.One2many(
        comodel_name="waterpark.checklist.execution.line",
        inverse_name="execution_id",
        string="Lines",
        ondelete="cascade",
    )

    conforming_count = fields.Integer(
        string="Conforming Count", compute="_compute_line_counts"
    )
    non_conforming_count = fields.Integer(
        string="Non-Conforming Count", compute="_compute_line_counts"
    )
    pending_required_count = fields.Integer(
        string="Pending Required Count", compute="_compute_line_counts"
    )
    blocking_nonconforming_count = fields.Integer(
        string="Blocking Non-Conforming Count",
        compute="_compute_line_counts",
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    _waterpark_checklist_execution_attraction_date_uniq = models.Constraint(
        'UNIQUE(attraction_id, execution_date)',
        'A checklist execution already exists for this attraction on this date.',
    )
    _waterpark_checklist_execution_closed_reason_check = models.Constraint(
        "CHECK(state != 'closed' OR (closure_reason_code IS NOT NULL AND closure_reason IS NOT NULL))",
        'A closed execution requires a closure reason code and a closure reason.',
    )

    @api.depends("execution_date", "attraction_id")
    def _compute_name(self):
        for record in self:
            record.name = "%s — %s" % (
                record.execution_date or "",
                record.attraction_id.name or "",
            )

    @api.depends(
        "line_ids.result", "line_ids.is_required", "line_ids.is_blocking"
    )
    def _compute_line_counts(self):
        for record in self:
            lines = record.line_ids
            record.conforming_count = len(
                [line for line in lines if line.result == "conforming"]
            )
            record.non_conforming_count = len(
                [line for line in lines if line.result == "non_conforming"]
            )
            record.pending_required_count = len(
                [
                    line
                    for line in lines
                    if line.result == "pending" and line.is_required
                ]
            )
            record.blocking_nonconforming_count = len(
                [
                    line
                    for line in lines
                    if line.result == "non_conforming" and line.is_blocking
                ]
            )

    # -- Guards -------------------------------------------------------------

    def _check_day_not_validated(self, execution_date, company_id):
        if not execution_date or not company_id:
            return
        validated = self.env["waterpark.daily.closure"].search_count(
            [
                ("closure_date", "=", execution_date),
                ("company_id", "=", company_id),
                ("state", "=", "validated"),
            ]
        )
        if validated:
            raise ValidationError(
                _("Validated day: the operating proof is locked.")
            )

    def _check_no_duplicate_execution(self, vals_list, exclude_by_index=None):
        seen = set()
        for index, vals in enumerate(vals_list):
            attraction_id = vals.get("attraction_id")
            execution_date = vals.get("execution_date")
            if not attraction_id or not execution_date:
                continue
            key = (attraction_id, execution_date)
            if key in seen:
                raise ValidationError(
                    _(
                        "A checklist execution already exists for this attraction on this date."
                    )
                )
            seen.add(key)
        if seen:
            attraction_ids = list({item[0] for item in seen})
            dates = list({item[1] for item in seen})
            domain = [
                ("attraction_id", "in", attraction_ids),
                ("execution_date", "in", dates),
            ]
            existing = self.search(domain)
            for record in existing:
                key = (record.attraction_id.id, record.execution_date)
                if key in seen:
                    excluded = exclude_by_index or {}
                    if record.id in excluded.get(key, ()):
                        continue
                    raise ValidationError(
                        _(
                            "A checklist execution already exists for this attraction on this date."
                        )
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("template_name_snapshot") and vals.get("template_id"):
                template = self.env["waterpark.checklist.template"].browse(
                    vals["template_id"]
                )
                if template.exists():
                    vals["template_name_snapshot"] = template.name
            company_id = vals.get("company_id")
            if not company_id and vals.get("attraction_id"):
                attraction = self.env["waterpark.attraction"].browse(
                    vals["attraction_id"]
                )
                if attraction.exists():
                    company_id = attraction.company_id.id
            self._check_day_not_validated(
                vals.get("execution_date"), company_id or self.env.company.id
            )
        self._check_no_duplicate_execution(vals_list)
        # Lines created atomically with a non-draft parent must skip the
        # write lock (creation context); later writes stay locked.
        # Strip the flag from the returned recordset: its env must not
        # keep bypassing the line lock on subsequent writes.
        recordset = self.with_context(waterpark_creation=True)
        records = super(WaterparkChecklistExecution, recordset).create(vals_list)
        return records.with_context(waterpark_creation=False)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of a checklist execution cannot be changed.")
                    )
        internal = self.env.context.get("waterpark_internal_write")
        if "state" in vals and not internal:
            raise ValidationError(
                _(
                    "Execution state changes only through the workflow buttons."
                )
            )
        for record in self:
            self._check_day_not_validated(
                vals.get("execution_date", record.execution_date),
                record.company_id.id,
            )
        if "attraction_id" in vals or "execution_date" in vals:
            merged_list = []
            exclude_by_index = {}
            for index, record in enumerate(self):
                merged = {
                    "attraction_id": vals.get(
                        "attraction_id", record.attraction_id.id
                    ),
                    "execution_date": vals.get(
                        "execution_date", record.execution_date
                    ),
                }
                merged_list.append(merged)
                key = (merged["attraction_id"], merged["execution_date"])
                exclude_by_index.setdefault(key, set()).add(record.id)
            self._check_no_duplicate_execution(
                merged_list, exclude_by_index=exclude_by_index
            )
        return super().write(vals)

    def unlink(self):
        for record in self:
            self._check_day_not_validated(
                record.execution_date, record.company_id.id
            )
            if record.state != "draft":
                raise UserError(
                    _(
                        "Only a draft checklist execution can be deleted."
                    )
                )
        return super().unlink()

    @api.constrains(
        "state", "closure_reason_code", "closure_reason"
    )
    def _check_closed_reason(self):
        for record in self:
            if record.state == "closed":
                if not record.closure_reason_code or not record.closure_reason:
                    raise ValidationError(
                        _(
                            "A closed execution requires a closure reason code and a closure reason."
                        )
                    )

    # -- Workflow buttons ---------------------------------------------------

    def _write_workflow(self, vals):
        return self.with_context(waterpark_internal_write=True).write(vals)

    def action_complete_checklist(self):
        for record in self:
            if record.state != "draft":
                raise ValidationError(
                    _("Only a draft checklist can be completed.")
                )
            if record.pending_required_count > 0:
                labels = [
                    line.name
                    for line in record.line_ids
                    if line.result == "pending" and line.is_required
                ]
                raise ValidationError(
                    _("Required items not filled: %s") % ", ".join(labels)
                )
            new_state = (
                "blocked"
                if record.blocking_nonconforming_count > 0
                else "done"
            )
            record._write_workflow(
                {
                    "state": new_state,
                    "executor_id": self.env.user.id,
                    "completed_at": fields.Datetime.now(),
                }
            )
        return True

    def action_mark_closed_motivated(self):
        for record in self:
            if record.state not in ("draft", "blocked"):
                raise ValidationError(
                    _("Only a draft or blocked checklist can be closed motivated.")
                )
            if not record.closure_reason_code or not record.closure_reason:
                raise ValidationError(
                    _(
                        "Enter the closure reason, save the record, then close."
                    )
                )
            record._write_workflow(
                {
                    "state": "closed",
                    "executor_id": self.env.user.id,
                    "completed_at": fields.Datetime.now(),
                }
            )
        return True

    def action_reopen_to_draft(self):
        if not is_waterpark_manager(self.env):
            raise AccessError(
                _("Only a park manager can reopen a blocked checklist.")
            )
        for record in self:
            if record.state != "blocked":
                raise ValidationError(
                    _("Only a blocked checklist can be reopened to draft.")
                )
            self._check_day_not_validated(
                record.execution_date, record.company_id.id
            )
            record._write_workflow(
                {
                    "state": "draft",
                    "executor_id": False,
                    "completed_at": False,
                }
            )
        return True

    # -- Daily generation (spec 7.1 / 7.2) ---------------------------------

    @api.model
    def _get_checklist_template_for_attraction(self, attraction):
        templates = self.env["waterpark.checklist.template"].search(
            [
                ("company_id", "=", attraction.company_id.id),
                ("is_active", "=", True),
            ],
            order="id",
        )
        tiers = [
            [t for t in templates if t.attraction_id and t.attraction_id.id == attraction.id],
            [
                t
                for t in templates
                if not t.attraction_id
                and t.attraction_type
                and t.attraction_type == attraction.attraction_type
            ],
            [
                t
                for t in templates
                if not t.attraction_id and not t.attraction_type
            ],
        ]
        for tier in tiers:
            if tier:
                if len(tier) > 1:
                    _logger.warning(
                        "Ambiguous checklist templates for attraction %s: using template id %s.",
                        attraction.code,
                        tier[0].id,
                    )
                return tier[0]
        return self.env["waterpark.checklist.template"]

    @api.model
    def generate_daily_checklists(self, execution_date=None):
        if not execution_date:
            execution_date = fields.Date.context_today(self)
        created_count = 0
        for company in self.env.companies:
            company_env = self.with_company(company)
            attractions = self.env["waterpark.attraction"].with_company(
                company
            ).search(
                [("company_id", "=", company.id), ("is_active", "=", True)],
                order="code",
            )
            for attraction in attractions:
                template = company_env._get_checklist_template_for_attraction(
                    attraction
                )
                if not template:
                    _logger.info(
                        "No checklist template for attraction %s (company %s): skipped.",
                        attraction.code,
                        company.name,
                    )
                    continue
                # Skip validated days so the create lock never breaks the batch.
                validated = self.env["waterpark.daily.closure"].search_count(
                    [
                        ("closure_date", "=", execution_date),
                        ("company_id", "=", company.id),
                        ("state", "=", "validated"),
                    ]
                )
                if validated:
                    _logger.info(
                        "Validated closure for %s company %s: generation skipped.",
                        execution_date,
                        company.name,
                    )
                    continue
                existing = self.env[
                    "waterpark.checklist.execution"
                ].with_company(company).search_count(
                    [
                        ("attraction_id", "=", attraction.id),
                        ("execution_date", "=", execution_date),
                    ]
                )
                if existing:
                    continue
                line_commands = []
                for line in template.line_ids:
                    line_commands.append(
                        Command.create(
                            {
                                "sequence": line.sequence,
                                "name": line.name,
                                "instruction": line.instruction,
                                "result": "pending",
                                "is_required": line.is_required,
                                "is_blocking": line.is_blocking,
                            }
                        )
                    )
                self.env["waterpark.checklist.execution"].with_company(
                    company
                ).create(
                    {
                        "attraction_id": attraction.id,
                        "template_id": template.id,
                        "execution_date": execution_date,
                        "company_id": company.id,
                        "line_ids": line_commands,
                    }
                )
                created_count += 1
        return created_count

    # -- Missing checklist alert (spec 7.3) --------------------------------

    @api.model
    def action_alert_missing_checklists(self):
        today = fields.Date.context_today(self)
        now_local = fields.Datetime.context_timestamp(
            self, fields.Datetime.now()
        )
        current_minutes = now_local.hour * 60 + now_local.minute
        executions = self.search(
            [
                ("execution_date", "=", today),
                ("state", "=", "draft"),
                ("company_id", "=", self.env.company.id),
            ]
        )
        created = 0
        model = self.env["ir.model"]._get(self._name)
        for execution in executions:
            attraction = execution.attraction_id
            if not attraction or not attraction.is_active:
                continue
            if current_minutes < int(attraction.expected_open_time * 60):
                continue
            summary = _(
                "Checklist d'ouverture non exécutée — %s"
            ) % attraction.name
            existing = self.env["mail.activity"].search_count(
                [
                    ("res_model_id", "=", model.id),
                    ("res_id", "=", execution.id),
                    ("summary", "=", summary),
                ]
            )
            if existing:
                continue
            user = attraction.responsible_id or first_manager_user(
                self.env, self.env.company
            )
            schedule_activity(
                self.env,
                execution,
                summary,
                user,
                today,
                note=_(
                    "The opening checklist is still a draft past the expected opening time."
                ),
            )
            created += 1
        return created

class WaterparkChecklistExecutionLine(models.Model):
    _name = "waterpark.checklist.execution.line"
    _description = "Waterpark Checklist Execution Line"
    _order = "sequence, id"

    execution_id = fields.Many2one(
        comodel_name="waterpark.checklist.execution",
        string="Execution",
        required=True,
        ondelete="cascade",
        index=True,
        check_company=True,
    )
    sequence = fields.Integer(string="Sequence", required=True, default=10)
    name = fields.Char(string="Item", required=True)
    instruction = fields.Text(string="Instruction")
    result = fields.Selection(
        string="Result",
        selection=[
            ("pending", "Pending"),
            ("conforming", "Conforming"),
            ("non_conforming", "Non-Conforming"),
            ("not_applicable", "Not Applicable"),
        ],
        required=True,
        default="pending",
    )
    is_required = fields.Boolean(
        string="Required", required=True, default=True
    )
    is_blocking = fields.Boolean(
        string="Blocking", required=True, default=False
    )
    comment = fields.Text(string="Comment")
    photo = fields.Binary(string="Photo", attachment=True)
    photo_filename = fields.Char(string="Photo Filename")
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=False,
        default=False,
        index=True,
        ondelete="cascade",
    )

    _waterpark_checklist_execution_line_uniq = models.Constraint(
        'UNIQUE(execution_id, sequence)',
        'Sequence already used in this execution.',
    )

    def _check_parent_editable(self, parent, force=False):
        # force=True (write/unlink): the creation context must never
        # bypass the lock outside of create(), even if it leaked into
        # the recordset env that created the parent.
        if self.env.context.get("waterpark_creation") and not force:
            return
        if parent and parent.state != "draft":
            raise ValidationError(
                _(
                    "Checklist finished: reopen it (manager) before editing a line."
                )
            )

    def _inherit_company_and_check(self, vals_list):
        seen = set()
        for vals in vals_list:
            execution_id = vals.get("execution_id")
            if not execution_id:
                continue
            parent = self.env["waterpark.checklist.execution"].browse(
                execution_id
            )
            self._check_parent_editable(parent)
            parent._check_day_not_validated(
                parent.execution_date, parent.company_id.id
            )
            if "company_id" not in vals or not vals.get("company_id"):
                vals["company_id"] = parent.company_id.id
            elif vals["company_id"] != parent.company_id.id:
                raise ValidationError(
                    _("Line company must match its execution company.")
                )
            sequence = vals.get("sequence", 10)
            key = (execution_id, sequence)
            if key in seen:
                raise ValidationError(
                    _("Sequence already used in this execution.")
                )
            seen.add(key)
        if seen:
            execution_ids = list({item[0] for item in seen})
            sequences = list({item[1] for item in seen})
            existing = self.search(
                [
                    ("execution_id", "in", execution_ids),
                    ("sequence", "in", sequences),
                ]
            )
            for record in existing:
                key = (record.execution_id.id, record.sequence)
                if key in seen:
                    raise ValidationError(
                        _("Sequence already used in this execution.")
                    )
        return vals_list

    @api.model_create_multi
    def create(self, vals_list):
        self._inherit_company_and_check(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        for record in self:
            self._check_parent_editable(record.execution_id, force=True)
            record.execution_id._check_day_not_validated(
                record.execution_id.execution_date,
                record.execution_id.company_id.id,
            )
            if "company_id" in vals:
                if (
                    vals["company_id"]
                    and record.execution_id
                    and vals["company_id"] != record.execution_id.company_id.id
                ):
                    raise ValidationError(
                        _("Line company must match its execution company.")
                    )
        return super().write(vals)

    def unlink(self):
        for record in self:
            self._check_parent_editable(record.execution_id, force=True)
            record.execution_id._check_day_not_validated(
                record.execution_id.execution_date,
                record.execution_id.company_id.id,
            )
        return super().unlink()

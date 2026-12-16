# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .waterpark_checklist_execution import (
    first_manager_user,
    is_waterpark_manager,
    schedule_activity,
)

class WaterparkWaterTest(models.Model):
    _name = "waterpark.water.test"
    _description = "Waterpark Water Test"
    # mail.thread is required in Odoo 18: mail.activity.create() calls
    # message_subscribe/message_notify on the linked record (spec 7.6
    # creates activities on water tests). No chatter is shown in views.
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "test_date desc, tested_at desc, id desc"
    _check_company_auto = True

    name = fields.Char(string="Name", compute="_compute_name", store=True)
    attraction_id = fields.Many2one(
        comodel_name="waterpark.attraction",
        string="Basin",
        required=True,
        ondelete="restrict",
        index=True,
        check_company=True,
    )
    test_date = fields.Date(
        string="Test Date",
        required=True,
        default=lambda self: fields.Date.context_today(self),
        index=True,
    )
    tested_at = fields.Datetime(
        string="Tested At",
        required=True,
        default=fields.Datetime.now,
    )
    tester_id = fields.Many2one(
        comodel_name="res.users",
        string="Tested By",
        required=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    state = fields.Selection(
        string="State",
        selection=[
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
        ],
        required=True,
        default="draft",
    )
    notes = fields.Text(string="Notes")
    line_ids = fields.One2many(
        comodel_name="waterpark.water.test.line",
        inverse_name="test_id",
        string="Lines",
        ondelete="cascade",
    )
    is_out_of_range = fields.Boolean(
        string="Out of Range",
        compute="_compute_is_out_of_range",
        store=True,
    )
    line_count = fields.Integer(
        string="Lines Count", compute="_compute_line_count"
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    @api.depends("test_date", "attraction_id")
    def _compute_name(self):
        for record in self:
            record.name = "%s — %s" % (
                record.test_date or "",
                record.attraction_id.name or "",
            )

    @api.depends("line_ids.result")
    def _compute_is_out_of_range(self):
        for record in self:
            record.is_out_of_range = any(
                line.result == "out_of_range" for line in record.line_ids
            )

    @api.depends("line_ids")
    def _compute_line_count(self):
        for record in self:
            record.line_count = len(record.line_ids)

    # -- Guards -------------------------------------------------------------

    def _check_day_not_validated(self, test_date, company_id):
        if not test_date or not company_id:
            return
        validated = self.env["waterpark.daily.closure"].search_count(
            [
                ("closure_date", "=", test_date),
                ("company_id", "=", company_id),
                ("state", "=", "validated"),
            ]
        )
        if validated:
            raise ValidationError(
                _("Validated day: the operating proof is locked.")
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            company_id = vals.get("company_id")
            if not company_id and vals.get("attraction_id"):
                attraction = self.env["waterpark.attraction"].browse(
                    vals["attraction_id"]
                )
                if attraction.exists():
                    company_id = attraction.company_id.id
            self._check_day_not_validated(
                vals.get("test_date"), company_id or self.env.company.id
            )
        # Strip the creation flag from the returned recordset so later
        # line writes stay locked on confirmed tests (see execution).
        recordset = self.with_context(waterpark_creation=True)
        records = super(WaterparkWaterTest, recordset).create(vals_list)
        return records.with_context(waterpark_creation=False)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of a water test cannot be changed.")
                    )
        internal = self.env.context.get("waterpark_internal_write")
        if "state" in vals and not internal:
            raise ValidationError(
                _("Water test state changes only through the workflow buttons.")
            )
        for record in self:
            self._check_day_not_validated(
                vals.get("test_date", record.test_date),
                record.company_id.id,
            )
        return super().write(vals)

    def unlink(self):
        for record in self:
            self._check_day_not_validated(
                record.test_date, record.company_id.id
            )
            if record.state != "draft":
                raise UserError(
                    _("Only a draft water test can be deleted.")
                )
        return super().unlink()

    @api.constrains("attraction_id")
    def _check_attraction_is_basin(self):
        for record in self:
            if record.attraction_id.attraction_type not in (
                "pool",
                "children_pool",
            ):
                raise ValidationError(
                    _("Water tests are only allowed on pools and children pools.")
                )

    # -- Workflow -----------------------------------------------------------

    def _write_workflow(self, vals):
        return self.with_context(waterpark_internal_write=True).write(vals)

    def action_confirm_test(self):
        for record in self:
            if record.state != "draft":
                raise ValidationError(
                    _("Only a draft water test can be confirmed.")
                )
            if not record.line_ids:
                raise ValidationError(
                    _("A water test requires at least one line to be confirmed.")
                )
            record._write_workflow({"state": "confirmed"})
        return True

    def action_reopen_to_draft(self):
        if not is_waterpark_manager(self.env):
            raise AccessError(
                _("Only a park manager can reopen a confirmed water test.")
            )
        for record in self:
            if record.state != "confirmed":
                raise ValidationError(
                    _("Only a confirmed water test can be reopened to draft.")
                )
            self._check_day_not_validated(
                record.test_date, record.company_id.id
            )
            record._write_workflow({"state": "draft"})
        return True

    # -- Retest alert (spec 7.6) -------------------------------------------

    @api.model
    def action_alert_water_retests(self):
        today = fields.Date.context_today(self)
        groups = self.env[
            "waterpark.daily.closure"
        ]._get_pending_water_retests(today)
        created = 0
        model = self.env["ir.model"]._get(self._name)
        for group in groups:
            attraction = self.env["waterpark.attraction"].browse(
                group["attraction_id"]
            )
            parameter = self.env["waterpark.water.parameter"].browse(
                group["parameter_id"]
            )
            test = self.browse(group["test_id"])
            summary = _(
                "Out-of-threshold water not re-tested — %s — %s"
            ) % (attraction.name, parameter.name)
            existing = self.env["mail.activity"].search_count(
                [
                    ("res_model_id", "=", model.id),
                    ("summary", "=", summary),
                    ("date_deadline", "=", today),
                ]
            )
            if existing:
                continue
            user = attraction.responsible_id or first_manager_user(
                self.env, self.env.company
            )
            schedule_activity(
                self.env,
                test,
                summary,
                user,
                today,
                note=_(
                    "An out-of-range water result has not been retested on the same day."
                ),
            )
            created += 1
        return created

class WaterparkWaterTestLine(models.Model):
    _name = "waterpark.water.test.line"
    _description = "Waterpark Water Test Line"
    _order = "parameter_id, id"

    test_id = fields.Many2one(
        comodel_name="waterpark.water.test",
        string="Water Test",
        required=True,
        ondelete="cascade",
        index=True,
        check_company=True,
    )
    parameter_id = fields.Many2one(
        comodel_name="waterpark.water.parameter",
        string="Parameter",
        required=True,
        ondelete="restrict",
        check_company=True,
    )
    value = fields.Float(string="Value", required=True, digits=(16, 3))
    unit = fields.Char(
        string="Unit",
        related="parameter_id.unit",
        store=False,
        readonly=True,
    )
    min_value = fields.Float(
        string="Min Value (snapshot)", digits=(16, 3)
    )
    max_value = fields.Float(
        string="Max Value (snapshot)", digits=(16, 3)
    )
    result = fields.Selection(
        string="Result",
        selection=[
            ("conforming", "Conforming"),
            ("out_of_range", "Out of Range"),
            ("no_threshold", "No Threshold"),
        ],
        compute="_compute_result",
        store=True,
    )
    comment = fields.Text(string="Comment")
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=False,
        default=False,
        index=True,
        ondelete="cascade",
    )

    _waterpark_water_test_line_uniq = models.Constraint(
        'UNIQUE(test_id, parameter_id)',
        'This parameter already has a line in this water test.',
    )

    @api.depends("value", "min_value", "max_value")
    def _compute_result(self):
        # Odoo 18 Float reads an empty value as 0.0 (never False), so
        # "no threshold" must be tested by falsiness, not identity.
        # An explicit 0.0 threshold is therefore indistinguishable
        # from an absent one; inclusive bounds below keep spec 7.4.
        for record in self:
            min_value = record.min_value or False
            max_value = record.max_value or False
            if min_value is False and max_value is False:
                record.result = "no_threshold"
            elif (
                min_value is not False and record.value < min_value
            ) or (
                max_value is not False and record.value > max_value
            ):
                record.result = "out_of_range"
            else:
                record.result = "conforming"

    def _check_parent_editable(self, parent, force=False):
        # force=True (write/unlink): creation context must never
        # bypass the lock outside of create() (see execution lines).
        if self.env.context.get("waterpark_creation") and not force:
            return
        if parent and parent.state == "confirmed":
            raise ValidationError(
                _(
                    "Confirmed water test: lines are locked. Reopen it (manager) first."
                )
            )

    def _inherit_company_snapshot_and_check(self, vals_list):
        seen_params = set()
        for vals in vals_list:
            test_id = vals.get("test_id")
            parameter_id = vals.get("parameter_id")
            if not test_id:
                continue
            parent = self.env["waterpark.water.test"].browse(test_id)
            self._check_parent_editable(parent)
            parent._check_day_not_validated(
                parent.test_date, parent.company_id.id
            )
            if "company_id" not in vals or not vals.get("company_id"):
                vals["company_id"] = parent.company_id.id
            elif vals["company_id"] != parent.company_id.id:
                raise ValidationError(
                    _("Line company must match its water test company.")
                )
            if parameter_id:
                parameter = self.env["waterpark.water.parameter"].browse(
                    parameter_id
                )
                if parameter.company_id.id != parent.company_id.id:
                    raise ValidationError(
                        _(
                            "Parameter must belong to the same company as the water test."
                        )
                    )
                # Snapshot "si vide" (spec 4.7): absent or falsy in
                # vals (e.g. False sent by the web client) also copies.
                if not vals.get("min_value"):
                    vals["min_value"] = parameter.min_value
                if not vals.get("max_value"):
                    vals["max_value"] = parameter.max_value
                key = (test_id, parameter_id)
                if key in seen_params:
                    raise ValidationError(
                        _(
                            "This parameter already has a line in this water test."
                        )
                    )
                seen_params.add(key)
        if seen_params:
            test_ids = list({item[0] for item in seen_params})
            parameter_ids = list({item[1] for item in seen_params})
            existing = self.search(
                [
                    ("test_id", "in", test_ids),
                    ("parameter_id", "in", parameter_ids),
                ]
            )
            for record in existing:
                key = (record.test_id.id, record.parameter_id.id)
                if key in seen_params:
                    raise ValidationError(
                        _(
                            "This parameter already has a line in this water test."
                        )
                    )
        return vals_list

    @api.model_create_multi
    def create(self, vals_list):
        self._inherit_company_snapshot_and_check(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        for record in self:
            self._check_parent_editable(record.test_id, force=True)
            record.test_id._check_day_not_validated(
                record.test_id.test_date, record.test_id.company_id.id
            )
            if "company_id" in vals:
                if (
                    vals["company_id"]
                    and record.test_id
                    and vals["company_id"] != record.test_id.company_id.id
                ):
                    raise ValidationError(
                        _("Line company must match its water test company.")
                    )
            if "parameter_id" in vals and vals["parameter_id"]:
                parameter = self.env["waterpark.water.parameter"].browse(
                    vals["parameter_id"]
                )
                if parameter.company_id.id != record.test_id.company_id.id:
                    raise ValidationError(
                        _(
                            "Parameter must belong to the same company as the water test."
                        )
                    )
                if not vals.get("min_value"):
                    vals = dict(vals)
                    vals["min_value"] = parameter.min_value
                if not vals.get("max_value"):
                    vals = dict(vals)
                    vals["max_value"] = parameter.max_value
        return super().write(vals)

    def unlink(self):
        for record in self:
            self._check_parent_editable(record.test_id, force=True)
            record.test_id._check_day_not_validated(
                record.test_id.test_date, record.test_id.company_id.id
            )
        return super().unlink()

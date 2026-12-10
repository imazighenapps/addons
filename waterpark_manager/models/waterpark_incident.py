# -*- coding: utf-8 -*-
import datetime

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .waterpark_checklist_execution import (
    first_manager_user,
    is_waterpark_manager,
    schedule_activity,
)

class WaterparkIncident(models.Model):
    _name = "waterpark.incident"
    _description = "Waterpark Incident"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "occurred_at desc, id desc"
    _check_company_auto = True

    code = fields.Char(
        string="Code",
        required=True,
        index=True,
        readonly=True,
        copy=False,
    )
    attraction_id = fields.Many2one(
        comodel_name="waterpark.attraction",
        string="Attraction",
        required=True,
        ondelete="restrict",
        index=True,
        check_company=True,
    )
    occurred_at = fields.Datetime(
        string="Occurred At",
        required=True,
        default=fields.Datetime.now,
        index=True,
    )
    incident_date = fields.Date(
        string="Incident Date",
        compute="_compute_incident_date",
        store=True,
    )
    severity = fields.Selection(
        string="Severity",
        selection=[
            ("low", "Low"),
            ("medium", "Medium"),
            ("high", "High"),
            ("critical", "Critical"),
        ],
        required=True,
        default="medium",
        index=True,
    )
    state = fields.Selection(
        string="State",
        selection=[
            ("open", "Open"),
            ("in_progress", "In Progress"),
            ("closed", "Closed"),
        ],
        required=True,
        default="open",
        index=True,
        tracking=True,
    )
    description = fields.Text(string="Description", required=True)
    immediate_action = fields.Text(string="Immediate Action")
    root_cause = fields.Text(string="Root Cause")
    closure_notes = fields.Text(string="Closure Notes")
    reported_by = fields.Many2one(
        comodel_name="res.users",
        string="Reported By",
        required=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    closed_by = fields.Many2one(
        comodel_name="res.users",
        string="Closed By",
        ondelete="set null",
        readonly=True,
    )
    closed_at = fields.Datetime(string="Closed At", readonly=True)
    maintenance_ids = fields.One2many(
        comodel_name="waterpark.maintenance.order",
        inverse_name="incident_id",
        string="Maintenance Orders",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    _waterpark_incident_code_uniq = models.Constraint(
        'UNIQUE(code)',
        'An incident with this code already exists.',
    )
    _waterpark_incident_closed_notes_check = models.Constraint(
        "CHECK(state != 'closed' OR closure_notes IS NOT NULL)",
        'A closed incident requires closure notes.',
    )

    @api.depends("occurred_at")
    def _compute_incident_date(self):
        for record in self:
            record.incident_date = (
                record.occurred_at.date() if record.occurred_at else False
            )

    # -- Guards -------------------------------------------------------------

    def _check_day_not_validated(self, incident_date, company_id, exclude_id=False):
        if not incident_date or not company_id:
            return
        validated = self.env["waterpark.daily.closure"].search_count(
            [
                ("closure_date", "=", incident_date),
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
            if not vals.get("code"):
                code = self.env["ir.sequence"].next_by_code(
                    "waterpark.incident"
                )
                if not code:
                    raise UserError(
                        _(
                            "No sequence is defined for incidents. Please configure it."
                        )
                    )
                vals["code"] = code
            company_id = vals.get("company_id")
            if not company_id and vals.get("attraction_id"):
                attraction = self.env["waterpark.attraction"].browse(
                    vals["attraction_id"]
                )
                if attraction.exists():
                    company_id = attraction.company_id.id
            occurred_at = vals.get("occurred_at")
            incident_date = None
            if isinstance(occurred_at, datetime.datetime):
                incident_date = occurred_at.date()
            elif isinstance(occurred_at, datetime.date):
                incident_date = occurred_at
            self._check_day_not_validated(
                incident_date, company_id or self.env.company.id
            )
        return super().create(vals_list)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of an incident cannot be changed.")
                    )
        for record in self:
            occurred_at = vals.get("occurred_at", record.occurred_at)
            incident_date = None
            if isinstance(occurred_at, datetime.datetime):
                incident_date = occurred_at.date()
            elif isinstance(occurred_at, datetime.date):
                incident_date = occurred_at
            self._check_day_not_validated(
                incident_date, record.company_id.id
            )
        return super().write(vals)

    def unlink(self):
        for record in self:
            self._check_day_not_validated(
                record.incident_date, record.company_id.id
            )
            if record.state == "closed":
                raise UserError(
                    _("A closed incident cannot be deleted.")
                )
            if record.maintenance_ids:
                raise UserError(
                    _(
                        "An incident with linked maintenance orders cannot be deleted."
                    )
                )
        return super().unlink()

    @api.constrains("state", "closure_notes")
    def _check_closed_notes(self):
        for record in self:
            if record.state == "closed" and not record.closure_notes:
                raise ValidationError(
                    _("A closed incident requires closure notes.")
                )

    def _check_manager(self, message):
        if not is_waterpark_manager(self.env):
            raise AccessError(message)

    # -- Workflow -----------------------------------------------------------

    def action_start_progress(self):
        for record in self:
            if record.state != "open":
                raise ValidationError(
                    _("Only an open incident can move to in progress.")
                )
            record.write({"state": "in_progress"})
        return True

    def action_close_incident(self):
        self._check_manager(
            _("Only a park manager can close an incident.")
        )
        for record in self:
            if record.state == "closed":
                raise ValidationError(
                    _("This incident is already closed.")
                )
            if not record.closure_notes:
                raise ValidationError(
                    _(
                        "Enter closure notes, save the record, then close the incident."
                    )
                )
            record.write(
                {
                    "state": "closed",
                    "closed_by": self.env.user.id,
                    "closed_at": fields.Datetime.now(),
                }
            )
        return True

    def action_reopen_incident(self):
        self._check_manager(
            _("Only a park manager can reopen an incident.")
        )
        for record in self:
            if record.state != "closed":
                raise ValidationError(
                    _("Only a closed incident can be reopened.")
                )
            record.write(
                {
                    "state": "open",
                    "closed_by": False,
                    "closed_at": False,
                }
            )
        return True

    def action_create_maintenance_order(self):
        self.ensure_one()
        label = _("Follow-up incident %s") % self.code
        order = self.env["waterpark.maintenance.order"].create(
            {
                "name": label,
                "attraction_id": self.attraction_id.id,
                "incident_id": self.id,
                "description": label,
                "requested_by": self.env.user.id,
                "company_id": self.company_id.id,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Maintenance Order"),
            "res_model": "waterpark.maintenance.order",
            "view_mode": "list,form",
            "res_id": order.id,
            "domain": [("id", "=", order.id)],
            "context": {},
        }

    # -- Old critical incident alert (spec 7.6) -----------------------------

    @api.model
    def action_alert_old_critical_incidents(self):
        threshold = fields.Datetime.now() - datetime.timedelta(hours=24)
        today = fields.Date.context_today(self)
        incidents = self.search(
            [
                ("state", "!=", "closed"),
                ("severity", "in", ("high", "critical")),
                ("occurred_at", "<=", threshold),
            ]
        )
        created = 0
        model = self.env["ir.model"]._get(self._name)
        for incident in incidents:
            summary = _(
                "Incident critique ouvert depuis plus de 24 h — %s"
            ) % incident.code
            existing = self.env["mail.activity"].search_count(
                [
                    ("res_model_id", "=", model.id),
                    ("res_id", "=", incident.id),
                    ("summary", "=", summary),
                ]
            )
            if existing:
                continue
            if incident.reported_by and incident.reported_by.active:
                user = incident.reported_by
            else:
                user = first_manager_user(self.env, incident.company_id)
            schedule_activity(
                self.env,
                incident,
                summary,
                user,
                today,
                note=_(
                    "This high or critical incident has been open for more than 24 hours."
                ),
            )
            created += 1
        return created

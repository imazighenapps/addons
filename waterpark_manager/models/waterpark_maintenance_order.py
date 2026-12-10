# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .waterpark_checklist_execution import is_waterpark_manager

class WaterparkMaintenanceOrder(models.Model):
    _name = "waterpark.maintenance.order"
    _description = "Waterpark Maintenance Order"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "request_date desc, id desc"
    _check_company_auto = True

    code = fields.Char(
        string="Code",
        required=True,
        index=True,
        readonly=True,
        copy=False,
    )
    name = fields.Char(string="Name", required=True)
    attraction_id = fields.Many2one(
        comodel_name="waterpark.attraction",
        string="Attraction",
        required=True,
        ondelete="restrict",
        index=True,
        check_company=True,
    )
    incident_id = fields.Many2one(
        comodel_name="waterpark.incident",
        string="Incident",
        ondelete="set null",
        index=True,
        check_company=True,
    )
    description = fields.Text(string="Description", required=True)
    state = fields.Selection(
        string="State",
        selection=[
            ("requested", "Requested"),
            ("planned", "Planned"),
            ("done", "Done"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        default="requested",
        index=True,
        tracking=True,
    )
    priority = fields.Selection(
        string="Priority",
        selection=[
            ("low", "Low"),
            ("normal", "Normal"),
            ("high", "High"),
            ("urgent", "Urgent"),
        ],
        required=True,
        default="normal",
    )
    request_date = fields.Date(
        string="Request Date",
        required=True,
        default=lambda self: fields.Date.context_today(self),
    )
    planned_date = fields.Date(string="Planned Date")
    done_date = fields.Date(string="Done Date")
    assigned_user_id = fields.Many2one(
        comodel_name="res.users",
        string="Assigned To",
        ondelete="set null",
        domain=[("share", "=", False)],
    )
    requested_by = fields.Many2one(
        comodel_name="res.users",
        string="Requested By",
        required=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    completed_by = fields.Many2one(
        comodel_name="res.users",
        string="Completed By",
        ondelete="set null",
        readonly=True,
    )
    cancelled_by = fields.Many2one(
        comodel_name="res.users",
        string="Cancelled By",
        ondelete="set null",
        readonly=True,
    )
    cancelled_at = fields.Datetime(string="Cancelled At", readonly=True)
    cancellation_reason = fields.Text(string="Cancellation Reason")
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    _waterpark_maintenance_order_code_uniq = models.Constraint(
        'UNIQUE(code)',
        'A maintenance order with this code already exists.',
    )
    _waterpark_maintenance_order_cancelled_reason_check = models.Constraint(
        "CHECK(state != 'cancelled' OR cancellation_reason IS NOT NULL)",
        'A cancelled maintenance order requires a cancellation reason.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("code"):
                code = self.env["ir.sequence"].next_by_code(
                    "waterpark.maintenance"
                )
                if not code:
                    raise UserError(
                        _(
                            "No sequence is defined for maintenance orders. Please configure it."
                        )
                    )
                vals["code"] = code
        return super().create(vals_list)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of a maintenance order cannot be changed.")
                    )
        return super().write(vals)

    def unlink(self):
        for record in self:
            if record.state == "done":
                raise UserError(
                    _("A done maintenance order cannot be deleted.")
                )
        return super().unlink()

    @api.constrains(
        "request_date", "planned_date", "done_date", "state",
        "cancellation_reason",
    )
    def _check_dates_and_state(self):
        for record in self:
            if record.planned_date and record.request_date:
                if record.planned_date < record.request_date:
                    raise ValidationError(
                        _("Planned date cannot be before request date.")
                    )
            if record.done_date and record.request_date:
                if record.done_date < record.request_date:
                    raise ValidationError(
                        _("Done date cannot be before request date.")
                    )
            if record.state == "planned" and not record.planned_date:
                raise ValidationError(
                    _("A planned maintenance order requires a planned date.")
                )
            if record.state == "done" and not record.done_date:
                raise ValidationError(
                    _("A done maintenance order requires a done date.")
                )
            if record.state == "cancelled" and not record.cancellation_reason:
                raise ValidationError(
                    _(
                        "A cancelled maintenance order requires a cancellation reason."
                    )
                )

    def _check_manager(self, message):
        if not is_waterpark_manager(self.env):
            raise AccessError(message)

    # -- Workflow -----------------------------------------------------------

    def action_plan_maintenance(self):
        self._check_manager(
            _("Only a park manager can plan a maintenance order.")
        )
        for record in self:
            if record.state != "requested":
                raise ValidationError(
                    _("Only a requested maintenance order can be planned.")
                )
            if not record.planned_date:
                raise ValidationError(
                    _(
                        "Enter the planned date, save the record, then plan the order."
                    )
                )
            record.write({"state": "planned"})
        return True

    def action_mark_done(self):
        for record in self:
            if record.state != "planned":
                raise ValidationError(
                    _("Only a planned maintenance order can be marked done.")
                )
            vals = {
                "state": "done",
                "completed_by": self.env.user.id,
            }
            if not record.done_date:
                vals["done_date"] = fields.Date.context_today(self)
            record.write(vals)
        return True

    def action_cancel_maintenance(self):
        self._check_manager(
            _("Only a park manager can cancel a maintenance order.")
        )
        for record in self:
            if record.state not in ("requested", "planned"):
                raise ValidationError(
                    _(
                        "Only a requested or planned maintenance order can be cancelled."
                    )
                )
            if not record.cancellation_reason:
                raise ValidationError(
                    _(
                        "Enter the cancellation reason, save the record, then cancel the order."
                    )
                )
            record.write(
                {
                    "state": "cancelled",
                    "cancelled_by": self.env.user.id,
                    "cancelled_at": fields.Datetime.now(),
                }
            )
        return True

    # -- Due orders action (spec 9) -----------------------------------------

    @api.model
    def action_open_due_maintenances(self):
        today = fields.Date.context_today(self)
        due = self.search(
            [
                ("company_id", "=", self.env.company.id),
                ("state", "in", ("requested", "planned")),
                "|",
                ("planned_date", "=", False),
                ("planned_date", "<=", today),
            ],
            order="planned_date, id",
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Due Maintenance Orders"),
            "res_model": "waterpark.maintenance.order",
            "view_mode": "list,form",
            "domain": [("id", "in", due.ids)],
            "context": {},
        }

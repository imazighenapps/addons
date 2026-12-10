# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

class WaterparkPlanningAssignment(models.Model):
    _name = "waterpark.planning.assignment"
    _description = "Waterpark Planning Assignment"
    _order = "shift_start, id"
    _check_company_auto = True

    name = fields.Char(string="Name", compute="_compute_name", store=True)
    assignment_date = fields.Date(
        string="Assignment Date",
        required=True,
        default=lambda self: fields.Date.context_today(self),
        index=True,
    )
    shift_start = fields.Datetime(string="Shift Start", required=True)
    shift_end = fields.Datetime(string="Shift End", required=True)
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Assigned User",
        required=True,
        ondelete="restrict",
        index=True,
        domain=[("share", "=", False)],
    )
    role = fields.Selection(
        string="Role",
        selection=[
            ("operator", "Operator"),
            ("lifeguard", "Lifeguard"),
            ("supervisor", "Supervisor"),
            ("maintenance", "Maintenance"),
            ("attendant", "Attendant"),
        ],
        required=True,
        default="operator",
    )
    attraction_id = fields.Many2one(
        comodel_name="waterpark.attraction",
        string="Attraction",
        ondelete="set null",
        index=True,
        check_company=True,
    )
    notes = fields.Text(string="Notes")
    state = fields.Selection(
        string="State",
        selection=[
            ("planned", "Planned"),
            ("confirmed", "Confirmed"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        default="planned",
    )
    color = fields.Integer(
        string="Color", compute="_compute_color", store=True
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )

    _waterpark_planning_assignment_shift_check = models.Constraint(
        'CHECK(shift_end > shift_start)',
        'Shift end must be after shift start.',
    )

    @api.depends("assignment_date", "user_id")
    def _compute_name(self):
        for record in self:
            record.name = "%s — %s" % (
                record.assignment_date or "",
                record.user_id.name or "",
            )

    @api.depends("role")
    def _compute_color(self):
        colors = {
            "operator": 1,
            "lifeguard": 2,
            "supervisor": 3,
            "attendant": 5,
            "maintenance": 11,
        }
        for record in self:
            record.color = colors.get(record.role, 0)

    @api.constrains("shift_start", "shift_end")
    def _check_shift_order(self):
        for record in self:
            if record.shift_start and record.shift_end:
                if record.shift_end <= record.shift_start:
                    raise ValidationError(
                        _("Shift end must be after shift start.")
                    )

    # -- Overlap guard (spec 5.1) ------------------------------------------

    def _check_overlap(self, user_id, company_id, start, end, exclude_ids=()):
        domain = [
            ("user_id", "=", user_id),
            ("company_id", "=", company_id),
            ("state", "!=", "cancelled"),
            ("shift_start", "<", end),
            ("shift_end", ">", start),
        ]
        if exclude_ids:
            domain.append(("id", "not in", list(exclude_ids)))
        overlapping = self.search(domain, limit=1)
        if overlapping:
            raise ValidationError(
                _(
                    "This user already has a planning assignment overlapping this shift."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        seen = []
        for vals in vals_list:
            user_id = vals.get("user_id")
            company_id = vals.get("company_id") or self.env.company.id
            start = vals.get("shift_start")
            end = vals.get("shift_end")
            state = vals.get("state", "planned")
            if user_id and start and end and state != "cancelled":
                if end <= start:
                    raise ValidationError(
                        _("Shift end must be after shift start.")
                    )
                for other in seen:
                    if (
                        other["user_id"] == user_id
                        and other["company_id"] == company_id
                        and other["state"] != "cancelled"
                        and start < other["shift_end"]
                        and other["shift_start"] < end
                    ):
                        raise ValidationError(
                            _(
                                "This user already has a planning assignment overlapping this shift."
                            )
                        )
                self._check_overlap(user_id, company_id, start, end)
                seen.append(
                    {
                        "user_id": user_id,
                        "company_id": company_id,
                        "shift_start": start,
                        "shift_end": end,
                        "state": state,
                    }
                )
        return super().create(vals_list)

    def write(self, vals):
        if "company_id" in vals:
            for record in self:
                if vals["company_id"] != record.company_id.id:
                    raise ValidationError(
                        _("Company of a planning assignment cannot be changed.")
                    )
        merged_rows = []
        for record in self:
            merged = {
                "user_id": vals.get("user_id", record.user_id.id),
                "company_id": record.company_id.id,
                "shift_start": vals.get("shift_start", record.shift_start),
                "shift_end": vals.get("shift_end", record.shift_end),
                "state": vals.get("state", record.state),
                "id": record.id,
            }
            merged_rows.append(merged)
        for index, merged in enumerate(merged_rows):
            if merged["state"] == "cancelled":
                continue
            if merged["shift_end"] <= merged["shift_start"]:
                raise ValidationError(
                    _("Shift end must be after shift start.")
                )
            self._check_overlap(
                merged["user_id"],
                merged["company_id"],
                merged["shift_start"],
                merged["shift_end"],
                exclude_ids=[merged["id"]],
            )
            for other in merged_rows[:index]:
                if other["state"] == "cancelled":
                    continue
                if (
                    other["user_id"] == merged["user_id"]
                    and other["company_id"] == merged["company_id"]
                    and merged["shift_start"] < other["shift_end"]
                    and other["shift_start"] < merged["shift_end"]
                ):
                    raise ValidationError(
                        _(
                            "This user already has a planning assignment overlapping this shift."
                        )
                    )
        return super().write(vals)

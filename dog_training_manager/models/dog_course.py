# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo import _


class DogCourse(models.Model):
    _name = "dog.course"
    _description = "Training Course"
    _order = "format, level, name"

    name = fields.Char(required=True, translate=True)
    format = fields.Selection(
        [("group", "Group classes"), ("private", "Private coaching"),
         ("board_train", "Board & train"), ("consultation", "Consultation")],
        default="group", required=True)
    level = fields.Selection(
        [("puppy", "Puppy"), ("basic", "Basic"), ("intermediate", "Intermediate"),
         ("advanced", "Advanced"), ("reactivity", "Reactivity rehab")],
        default="basic", required=True)
    sessions_count = fields.Integer(
        string="Sessions in the program", default=6,
        help="Number of sessions in the full program (group/private).")
    price = fields.Monetary(
        string="Price (per session / per day)", currency_field="currency_id",
        help="Per session for group/private formats, per day for board & train.")
    min_dogs = fields.Integer(string="Minimum dogs", default=3)
    max_dogs = fields.Integer(string="Maximum dogs", default=8, required=True)
    description = fields.Text(translate=True)
    goals = fields.Text(string="Program goals", translate=True)
    skill_ids = fields.One2many(
        "dog.skill", "course_id", string="Skills curriculum")
    session_ids = fields.One2many(
        "dog.session", "course_id", string="Sessions")
    session_count = fields.Integer(compute="_compute_session_count")
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    @api.depends("session_ids")
    def _compute_session_count(self):
        for course in self:
            course.session_count = len(course.session_ids)

    @api.constrains("min_dogs", "max_dogs")
    def _check_group_size(self):
        for course in self:
            if course.max_dogs < 1:
                raise ValidationError(_("Maximum dogs must be at least 1."))
            if course.min_dogs and course.min_dogs > course.max_dogs:
                raise ValidationError(_(
                    "Minimum dogs cannot exceed maximum dogs."))

    def action_open_sessions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Sessions"),
            "res_model": "dog.session",
            "view_mode": "list,form,calendar",
            "domain": [("course_id", "=", self.id)],
            "context": {"default_course_id": self.id},
        }

# -*- coding: utf-8 -*-
from odoo import api, fields, models


class CookingCourse(models.Model):
    _name = "cooking.course"
    _description = "Cooking Course"
    _order = "level, name"

    name = fields.Char(required=True, translate=True)
    level = fields.Selection(
        [("beginner", "Beginner"), ("intermediate", "Intermediate"),
         ("advanced", "Advanced"), ("kids", "Kids"),
         ("corporate", "Corporate team building")],
        default="beginner", required=True)
    duration_hours = fields.Float(string="Duration (hours)", default=3.0)
    price_per_person = fields.Monetary(
        string="Price per person", currency_field="currency_id")
    min_participants = fields.Integer(
        string="Minimum participants", default=4,
        help="A session cannot be confirmed below this number of booked seats.")
    max_participants = fields.Integer(
        string="Maximum participants", default=12, required=True)
    description = fields.Text(translate=True, help="Menu and highlights of the course")
    program = fields.Text(
        string="Program", translate=True,
        help="Step-by-step program of the class")
    currency_id = fields.Many2one(
        related="company_id.currency_id", store=True, readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company)
    session_ids = fields.One2many(
        "cooking.session", "course_id", string="Sessions")
    session_count = fields.Integer(compute="_compute_session_count")
    active = fields.Boolean(default=True)

    @api.depends("session_ids")
    def _compute_session_count(self):
        for course in self:
            course.session_count = len(course.session_ids)

    def action_open_sessions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Sessions",
            "res_model": "cooking.session",
            "view_mode": "list,form,calendar",
            "domain": [("course_id", "=", self.id)],
            "context": {"default_course_id": self.id},
        }

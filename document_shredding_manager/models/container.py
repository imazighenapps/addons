# -*- coding: utf-8 -*-
from odoo import fields, models

CONTAINER_TYPES = [
    ("console", "Console"),
    ("bin", "Bin"),
    ("sack_frame", "Sack Frame"),
]

CONTAINER_STATUSES = [
    ("at_customer", "At Customer"),
    ("at_depot", "At Depot"),
    ("in_transit", "In Transit"),
    ("destroyed", "Destroyed"),
    ("maintenance", "Maintenance"),
    ("out_of_service", "Out of Service"),
]


class ShredContainer(models.Model):
    _name = "shred.container"
    _description = "Shredding Container"
    _order = "code, id"
    _check_company_auto = True

    code = fields.Char(string="Container Code", required=True, tracking=True)
    container_type = fields.Selection(
        CONTAINER_TYPES, string="Container Type", required=True)
    service_point_id = fields.Many2one(
        "shred.service.point", string="Assigned Service Point",
        ondelete="set null", check_company=True)
    current_seal_no = fields.Char(string="Current Seal No.")
    status = fields.Selection(
        CONTAINER_STATUSES, string="Status", default="at_depot",
        required=True, tracking=True, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        index=True)

    _sql_constraints = [
        (
            "code_company_unique",
            "unique(code, company_id)",
            "A container with the same code already exists for this company.",
        ),
    ]

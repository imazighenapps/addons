# -*- coding: utf-8 -*-
from odoo import fields, models


class EcoTask(models.Model):
    _name = "eco.task"
    _description = "ECO Implementation Task"
    _order = "eco_id, sequence, id"

    eco_id = fields.Many2one("eco.request", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="eco_id.company_id", store=True, readonly=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    responsible_id = fields.Many2one("res.users", default=lambda self: self.env.user)
    deadline = fields.Date()
    state = fields.Selection([
        ("todo", "To Do"), ("in_progress", "In Progress"), ("done", "Done"), ("blocked", "Blocked")
    ], default="todo", required=True, index=True)
    verification_required = fields.Boolean(default=True)
    evidence_note = fields.Text(string="Evidence / Proof")
    completed_date = fields.Date()

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_done(self):
        for rec in self:
            rec.write({'state': 'done', 'completed_date': fields.Date.context_today(rec)})

    def action_block(self):
        self.write({'state': 'blocked'})

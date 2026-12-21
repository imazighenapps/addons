# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class EcoApproval(models.Model):
    _name = "eco.approval"
    _description = "ECO Approval Step"
    _order = "eco_id, sequence, id"

    eco_id = fields.Many2one("eco.request", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="eco_id.company_id", store=True, readonly=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    required = fields.Boolean(default=True)
    approver_group_id = fields.Many2one("res.groups", string="Approver Group")
    approver_id = fields.Many2one("res.users", string="Approver")
    decision = fields.Selection([
        ("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")
    ], default="pending", required=True, tracking=False)
    decision_date = fields.Datetime(readonly=True)
    decision_user_id = fields.Many2one("res.users", string="Decided By", readonly=True)
    comment = fields.Text()

    def action_approve(self):
        for rec in self:
            if not rec._user_can_decide():
                raise UserError(_("You are not allowed to decide approval step '%s'.") % rec.name)
            rec.write({'decision': 'approved', 'decision_date': fields.Datetime.now(), 'decision_user_id': self.env.user.id})
            rec.eco_id.message_post(body=_("Approval step '%s' approved by %s.") % (rec.name, self.env.user.name))

    def action_reject(self):
        for rec in self:
            if not rec._user_can_decide():
                raise UserError(_("You are not allowed to decide approval step '%s'.") % rec.name)
            rec.write({'decision': 'rejected', 'decision_date': fields.Datetime.now(), 'decision_user_id': self.env.user.id})
            rec.eco_id.message_post(body=_("Approval step '%s' rejected by %s.") % (rec.name, self.env.user.name))

    def _user_can_decide(self):
        self.ensure_one()
        user = self.env.user
        if user.has_group('base.group_system'):
            return True
        if self.approver_id and self.approver_id == user:
            return True
        if self.approver_group_id and self.approver_group_id in user.groups_id:
            return True
        if not self.approver_id and not self.approver_group_id:
            return user.has_group('eco_flow_pro.group_ecoflowpro_manager')
        return False

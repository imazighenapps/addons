# -*- coding: utf-8 -*-
import json
from odoo import fields, models


class EcoSnapshot(models.Model):
    _name = "eco.snapshot"
    _description = "ECO Immutable Snapshot"
    _order = "create_date desc, id desc"

    eco_id = fields.Many2one("eco.request", required=True, ondelete="cascade", index=True, readonly=True)
    company_id = fields.Many2one(related="eco_id.company_id", store=True, readonly=True)
    name = fields.Char(required=True, readonly=True)
    snapshot_at = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True)
    user_id = fields.Many2one("res.users", default=lambda self: self.env.user, required=True, readonly=True)
    state = fields.Char(readonly=True)
    payload_json = fields.Text(string="Snapshot Payload", readonly=True)
    note = fields.Text(readonly=True)

    @staticmethod
    def _serialize(record):
        return json.dumps({
            'name': record.name,
            'title': record.title,
            'state': record.state,
            'product_tmpl_id': record.product_tmpl_id.id,
            'bom_id': record.bom_id.id,
            'eco_type': record.eco_type,
            'date_effectivity': str(record.date_effectivity) if record.date_effectivity else False,
            'lines': [{
                'component_id': l.component_id.id,
                'change_type': l.change_type,
                'old_qty': l.old_qty,
                'new_qty': l.new_qty,
            } for l in record.line_ids],
            'impacts': [{
                'discipline': i.discipline, 'risk_level': i.risk_level, 'conclusion': i.conclusion
            } for i in record.impact_ids],
            'affected': [{
                'type': a.object_type, 'ref': a.reference.display_name if a.reference else False, 'status': a.impact_status
            } for a in record.affected_object_ids],
            'approvals': [{
                'name': a.name, 'required': a.required, 'decision': a.decision
            } for a in record.approval_ids],
            'tasks': [{
                'name': t.name, 'state': t.state, 'verification_required': t.verification_required
            } for t in record.task_ids],
        }, ensure_ascii=False, default=str)

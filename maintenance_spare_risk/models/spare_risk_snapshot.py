# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class SpareRiskSnapshot(models.Model):
    _name = "spare.risk.snapshot"
    _description = "Spare Part Risk Snapshot"
    _inherit = ["mail.thread"]
    _order = "snapshot_date desc, id desc"

    name = fields.Char(default="New", copy=False, readonly=True)
    profile_id = fields.Many2one(
        "spare.risk.profile", required=True, ondelete="cascade", index=True, tracking=True)
    company_id = fields.Many2one(related="profile_id.company_id", store=True, readonly=True, index=True)
    product_id = fields.Many2one(related="profile_id.product_id", store=True, readonly=True)
    warehouse_id = fields.Many2one(related="profile_id.warehouse_id", store=True, readonly=True)
    snapshot_date = fields.Datetime(
        required=True, default=fields.Datetime.now, index=True, tracking=True)
    on_hand_qty = fields.Float(string="On Hand", readonly=True)
    incoming_qty = fields.Float(string="Incoming", readonly=True)
    available_qty = fields.Float(
        string="Available (On Hand + Incoming)", compute="_compute_available_qty", store=True)
    min_qty = fields.Float(related="profile_id.min_qty", store=True, readonly=True)
    safety_qty = fields.Float(related="profile_id.safety_qty", store=True, readonly=True)
    target_qty = fields.Float(related="profile_id.target_qty", store=True, readonly=True)
    lead_time_days = fields.Integer(related="profile_id.lead_time_days", store=True, readonly=True)
    criticality = fields.Selection(related="profile_id.criticality", store=True, readonly=True)
    alternative_count = fields.Integer(string="Active Alternatives", readonly=True)
    risk_score = fields.Float(string="Risk Score", readonly=True, tracking=True)
    risk_level = fields.Selection([
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
        ("critical", "Critical"),
    ], readonly=True, index=True, tracking=True)
    recommendation_type = fields.Selection([
        ("none", "No Action"),
        ("replenish", "Replenish"),
        ("transfer", "Transfer / Source"),
        ("repair", "Repair / Refurbish"),
        ("alternative", "Use Alternative Supplier"),
        ("review", "Review"),
    ], string="Recommended Action", readonly=True)
    breakdown = fields.Text(string="Risk Breakdown", readonly=True)
    state = fields.Selection([
        ("new", "New"),
        ("reviewed", "Reviewed"),
        ("actioned", "Actioned"),
    ], default="new", tracking=True)
    recommendation_id = fields.Many2one(
        "spare.recommendation", string="Recommendation", readonly=True, copy=False)

    @api.depends("on_hand_qty", "incoming_qty")
    def _compute_available_qty(self):
        for rec in self:
            rec.available_qty = (rec.on_hand_qty or 0.0) + (rec.incoming_qty or 0.0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("spare.risk.snapshot") or "New"
        return super().create(vals_list)

    @api.model
    def _compute_score(self, profile, on_hand, incoming):
        available = (on_hand or 0.0) + (incoming or 0.0)
        criticality_points = {"1": 10, "2": 20, "3": 30, "4": 40}.get(profile.criticality, 20)
        # Availability: 0-35
        if available <= 0:
            availability_points = 35
        elif available < profile.min_qty:
            availability_points = 28
        elif available < profile.safety_qty:
            availability_points = 20
        elif available < profile.target_qty:
            availability_points = 10
        else:
            availability_points = 0
        # Lead time: 0-15
        lt = profile.lead_time_days or 0
        if lt >= 30:
            lead_time_points = 15
        elif lt >= 14:
            lead_time_points = 10
        elif lt >= 7:
            lead_time_points = 6
        elif lt > 0:
            lead_time_points = 3
        else:
            lead_time_points = 0
        # Alternatives reduce risk: 0..10 penalty reduction
        alternative_count = len(profile.alternative_vendor_ids.filtered("active"))
        alternative_penalty = 10 if alternative_count == 0 else (5 if alternative_count == 1 else 0)
        score = min(100.0, criticality_points + availability_points + lead_time_points + alternative_penalty)
        if score >= 75:
            level = "critical"
        elif score >= 55:
            level = "high"
        elif score >= 35:
            level = "medium"
        else:
            level = "low"

        if available < profile.min_qty:
            rec_type = "replenish"
        elif available < profile.safety_qty:
            rec_type = "replenish" if alternative_count == 0 else "alternative"
        elif available < profile.target_qty:
            rec_type = "review"
        else:
            rec_type = "none"
        if level in ("critical", "high") and lt >= 14 and available < profile.target_qty:
            rec_type = "transfer" if alternative_count else "replenish"

        breakdown = _(
            "Criticality: %(crit)s pts | Availability: %(avail)s pts (on hand %(oh).2f, incoming %(inc).2f, min %(min).2f, safety %(safe).2f, target %(tgt).2f) | Lead time: %(lt)s pts (%(ltd)s days) | No/limited alternatives: %(alt)s pts (%(altc)s active). Total: %(total).1f/100.",
            crit=criticality_points,
            avail=availability_points,
            oh=on_hand or 0.0,
            inc=incoming or 0.0,
            min=profile.min_qty,
            safe=profile.safety_qty,
            tgt=profile.target_qty,
            lt=lead_time_points,
            ltd=lt,
            alt=alternative_penalty,
            altc=alternative_count,
            total=score,
        )
        return {
            "available_qty": available,
            "alternative_count": alternative_count,
            "risk_score": score,
            "risk_level": level,
            "recommendation_type": rec_type,
            "breakdown": breakdown,
        }

    @api.model
    def create_from_profile(self, profile):
        product = profile.product_id.with_company(profile.company_id)
        if profile.location_id:
            product = product.with_context(location=profile.location_id.id)
        elif profile.warehouse_id:
            product = product.with_context(warehouse_id=profile.warehouse_id.id)
        on_hand = product.qty_available
        incoming = product.incoming_qty
        vals = self._compute_score(profile, on_hand, incoming)
        vals.update({
            "profile_id": profile.id,
            "on_hand_qty": on_hand,
            "incoming_qty": incoming,
        })
        snapshot = self.create(vals)
        snapshot._create_or_update_recommendation()
        return snapshot

    def _create_or_update_recommendation(self):
        rec_model = self.env["spare.recommendation"]
        for snap in self:
            if snap.recommendation_type == "none":
                continue
            existing = rec_model.search([
                ("profile_id", "=", snap.profile_id.id),
                ("state", "in", ["draft", "ack"]),
            ], limit=1)
            vals = {
                "profile_id": snap.profile_id.id,
                "snapshot_id": snap.id,
                "recommendation_type": snap.recommendation_type,
                "risk_level": snap.risk_level,
                "quantity": max(0.0, snap.target_qty - snap.available_qty),
                "suggested_vendor_id": snap.profile_id.vendor_id.id,
                "note": snap.breakdown,
            }
            if existing:
                existing.write(vals)
                snap.recommendation_id = existing.id
            else:
                rec = rec_model.create(vals)
                snap.recommendation_id = rec.id

    def action_mark_reviewed(self):
        self.write({"state": "reviewed"})

    def action_mark_actioned(self):
        self.write({"state": "actioned"})

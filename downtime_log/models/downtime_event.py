# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class DowntimeEvent(models.Model):
    _name = "downtime.event"
    _description = "Downtime Event"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "start_at desc, id desc"

    name = fields.Char(
        required=True, tracking=True, copy=False,
        default=lambda self: self.env['ir.sequence'].next_by_code('downtime.event') or _('New'),
        help="Reference of the downtime event.")
    machine_id = fields.Many2one(
        "downtime.machine", string="Machine", required=True,
        ondelete="cascade", index=True, tracking=True)
    equipment_id = fields.Many2one('maintenance.equipment', string='Equipment', tracking=True)
    workcenter_id = fields.Many2one('mrp.workcenter', string='Work Center', tracking=True)
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order', tracking=True)
    category_id = fields.Many2one('downtime.category', string='Category', tracking=True)
    cause_id = fields.Many2one('downtime.cause', string='Cause', tracking=True)
    reason = fields.Char(string='Legacy Reason', tracking=True, help="Legacy free-text reason. Prefer Cause.")
    start_at = fields.Datetime(
        string="Start", required=True, default=fields.Datetime.now,
        tracking=True)
    end_at = fields.Datetime(string="End", tracking=True)
    duration_minutes = fields.Float(
        string="Duration (min)", compute="_compute_duration", store=True,
        help="Duration of the stop in minutes.")
    loss_rule_id = fields.Many2one('downtime.loss.rule', string='Loss Rule', tracking=True)
    loss_quantity = fields.Float(string='Lost Quantity', compute='_compute_loss', store=True)
    loss_cost = fields.Monetary(string='Loss Cost', compute='_compute_loss', store=True, currency_field='currency_id')
    currency_id = fields.Many2one(related='company_id.currency_id', store=True, readonly=True)
    state = fields.Selection(
        [("draft", "Draft"), ("confirmed", "Confirmed"), ("analyzed", "Analyzed"), ("closed", "Closed")],
        default="draft", required=True, tracking=True, index=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        index=True)
    note = fields.Text()
    analysis_note = fields.Text(string='Analysis')
    impact_note = fields.Text(string='Impact')

    @api.onchange('machine_id')
    def _onchange_machine_id(self):
        for rec in self:
            if rec.machine_id:
                rec.equipment_id = rec.machine_id.equipment_id
                rec.workcenter_id = rec.machine_id.workcenter_id

    @api.onchange('cause_id')
    def _onchange_cause_id(self):
        for rec in self:
            if rec.cause_id:
                rec.category_id = rec.cause_id.category_id
                if not rec.reason:
                    rec.reason = rec.cause_id.name

    @api.depends("start_at", "end_at")
    def _compute_duration(self):
        for event in self:
            if event.start_at and event.end_at:
                delta = event.end_at - event.start_at
                event.duration_minutes = max(delta.total_seconds() / 60.0, 0.0)
            else:
                event.duration_minutes = 0.0

    @api.depends('duration_minutes', 'loss_rule_id.quantity_per_hour', 'loss_rule_id.cost_per_hour')
    def _compute_loss(self):
        for rec in self:
            hours = (rec.duration_minutes or 0.0) / 60.0
            if rec.loss_rule_id:
                rec.loss_quantity = hours * rec.loss_rule_id.quantity_per_hour
                rec.loss_cost = hours * rec.loss_rule_id.cost_per_hour
            else:
                rec.loss_quantity = 0.0
                rec.loss_cost = 0.0

    @api.constrains("start_at", "end_at")
    def _check_dates(self):
        for event in self:
            if event.end_at and event.start_at and event.end_at < event.start_at:
                raise ValidationError(_(
                    "The end time of %s cannot be before its start time.",
                    event.name))

    @api.constrains('machine_id', 'start_at', 'end_at', 'state')
    def _check_overlap(self):
        for event in self:
            if not event.start_at or not event.machine_id:
                continue
            end = event.end_at or fields.Datetime.now()
            domain = [
                ('id', '!=', event.id),
                ('machine_id', '=', event.machine_id.id),
                ('state', '!=', 'draft'),
                ('start_at', '<', end),
            ]
            others = self.search(domain)
            for other in others:
                other_end = other.end_at or fields.Datetime.now()
                if other_end > event.start_at:
                    raise ValidationError(_(
                        "Downtime event %s overlaps with %s on the same machine.",
                        event.name, other.name))

    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                continue
            rec.state = 'confirmed'

    def action_analyze(self):
        for rec in self:
            if rec.state not in ('confirmed', 'closed'):
                raise ValidationError(_("Only confirmed or closed events can be analyzed: %s") % rec.name)
            if not rec.cause_id and not rec.reason:
                raise ValidationError(_("Set a cause or reason before analyzing %s.") % rec.name)
            rec.state = 'analyzed'

    def action_close(self):
        for rec in self:
            if rec.state == 'closed':
                continue
            end_at = rec.end_at or fields.Datetime.now()
            if end_at < rec.start_at:
                raise ValidationError(_("The end time of %s cannot be before its start time.") % rec.name)
            vals = {'state': 'closed', 'end_at': end_at}
            rec.write(vals)

    def action_close_stop(self):
        # backward compatibility
        self.action_close()
        return True

    def action_reset_draft(self):
        for rec in self:
            if rec.state == 'closed':
                raise ValidationError(_("Closed events cannot be reset to draft: %s") % rec.name)
            rec.state = 'draft'

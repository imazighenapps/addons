# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class AccountMove(models.Model):
    _inherit = 'account.move'

    chorus_service_code = fields.Char(string='Chorus Service Code')
    chorus_engagement_code = fields.Char(string='Chorus Engagement Code (EJ)')
    chorus_submission_id = fields.Many2one('chorus.pro.submission', string='Chorus Submission', copy=False, readonly=True)
    chorus_submission_ids = fields.One2many('chorus.pro.submission', 'move_id', string='Chorus Submissions')
    chorus_submission_count = fields.Integer(compute='_compute_chorus_submission_count')
    chorus_state = fields.Selection([
        ('draft', 'Draft'),
        ('ready', 'Ready'),
        ('deposited', 'Deposited'),
        ('in_transit', 'In Transit to Recipient'),
        ('made_available', 'Made Available to Recipient'),
        ('service_done', 'Service Done'),
        ('mandated', 'Mandated / DP Validated'),
        ('available_to_accountant', 'Made Available to Accountant'),
        ('registered', 'Registered'),
        ('payment_in_progress', 'Payment in Progress'),
        ('completed', 'Completed'),
        ('paid', 'Paid'),
        ('rejected', 'Rejected'),
        ('suspended', 'Suspended'),
        ('error', 'Error'),
    ], string='Chorus Status', readonly=True, copy=False)
    chorus_number = fields.Char(string='Chorus Pro Number', readonly=True, copy=False)
    chorus_rejection_reason = fields.Text(string='Chorus Rejection Reason', readonly=True, copy=False)
    chorus_last_sync_date = fields.Datetime(string='Chorus Last Sync', readonly=True, copy=False)

    @api.depends('chorus_submission_ids')
    def _compute_chorus_submission_count(self):
        for move in self:
            move.chorus_submission_count = len(move.chorus_submission_ids)

    @api.onchange('partner_id')
    def _onchange_partner_chorus_defaults(self):
        for move in self:
            if move.partner_id and not move.chorus_service_code:
                move.chorus_service_code = move.partner_id.chorus_service_code
            if move.partner_id and not move.chorus_engagement_code:
                move.chorus_engagement_code = move.partner_id.chorus_engagement_code

    def action_open_chorus_submissions(self):
        self.ensure_one()
        action = self.env.ref('chorus_pro_bridge.action_chorus_pro_submission').read()[0]
        action['domain'] = [('move_id', '=', self.id)]
        action['context'] = {
            'default_move_id': self.id,
            'default_partner_id': self.partner_id.id,
            'default_engagement_code': self.chorus_engagement_code or self.partner_id.chorus_engagement_code,
            'default_service_code': self.chorus_service_code or self.partner_id.chorus_service_code,
            'default_amount_total': self.amount_total,
            'default_currency_id': self.currency_id.id,
            'default_company_id': self.company_id.id,
        }
        if self.chorus_submission_count == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.chorus_submission_ids.id
        return action

    def action_create_chorus_submission(self):
        self.ensure_one()
        submission = self.env['chorus.pro.submission'].create({
            'move_id': self.id,
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'currency_id': self.currency_id.id,
            'amount_total': self.amount_total,
            'engagement_code': self.chorus_engagement_code or self.partner_id.chorus_engagement_code,
            'service_code': self.chorus_service_code or self.partner_id.chorus_service_code,
            'recipient_code': self.partner_id.chorus_recipient_code,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Chorus Pro Submission'),
            'res_model': 'chorus.pro.submission',
            'res_id': submission.id,
            'view_mode': 'form',
        }

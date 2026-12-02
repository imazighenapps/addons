# -*- coding: utf-8 -*-
import json
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from .chorus_api import ChorusProClient

_logger = logging.getLogger(__name__)

STATE_SELECTION = [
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
]


class ChorusProSubmission(models.Model):
    _name = 'chorus.pro.submission'
    _description = 'Chorus Pro Submission'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'submission_date desc, id desc'

    name = fields.Char(required=True, copy=False, default='New', tracking=True)
    connection_id = fields.Many2one(
        'chorus.pro.connection', required=True, ondelete='restrict', tracking=True,
        default=lambda self: self.env['chorus.pro.connection'].search([('company_id', '=', self.env.company.id), ('state', '=', 'active')], limit=1))
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company, index=True)
    move_id = fields.Many2one(
        'account.move', string='Customer Invoice', tracking=True,
        domain="[('move_type', 'in', ('out_invoice', 'out_refund')), ('company_id', '=', company_id)]")
    partner_id = fields.Many2one('res.partner', string='Public Customer', tracking=True)
    submission_date = fields.Date(default=fields.Date.context_today, tracking=True)
    engagement_code = fields.Char(string='Engagement Code (EJ)', tracking=True)
    service_code = fields.Char(string='Service Code', tracking=True)
    market_number = fields.Char(string='Market Number')
    recipient_code = fields.Char(string='Recipient Code / Service Code Destinataire')
    chorus_number = fields.Char(string='Chorus Pro Number', copy=False, tracking=True)
    chorus_status_raw = fields.Char(string='Raw Chorus Status', readonly=True, copy=False)
    amount_total = fields.Monetary(currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency', required=True, default=lambda self: self.env.company.currency_id)
    state = fields.Selection(STATE_SELECTION, default='draft', required=True, tracking=True, index=True)
    rejection_reason = fields.Text(string='Rejection Reason / Comment', tracking=True)
    comment = fields.Text(string='Submission Comment')
    payload = fields.Text(string='Last Payload / Response', readonly=True, copy=False)
    last_sync_date = fields.Datetime(readonly=True, copy=False)
    last_sync_message = fields.Text(readonly=True, copy=False)
    status_log_ids = fields.One2many('chorus.pro.status.log', 'submission_id', string='Status History')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('chorus.pro.submission') or 'CHR'
        records = super().create(vals_list)
        for rec in records:
            rec._sync_from_invoice()
        return records

    @api.onchange('move_id')
    def _onchange_move_id(self):
        for rec in self:
            rec._sync_from_invoice()

    def _sync_from_invoice(self):
        for rec in self:
            move = rec.move_id
            if not move:
                continue
            rec.partner_id = rec.partner_id or move.partner_id
            rec.currency_id = move.currency_id
            rec.amount_total = move.amount_total
            if not rec.engagement_code:
                rec.engagement_code = move.chorus_engagement_code or move.partner_id.chorus_engagement_code
            if not rec.service_code:
                rec.service_code = move.chorus_service_code or move.partner_id.chorus_service_code
            if not rec.recipient_code:
                rec.recipient_code = move.partner_id.chorus_recipient_code

    @api.constrains('amount_total')
    def _check_amount(self):
        for rec in self:
            if rec.amount_total < 0:
                raise ValidationError(_('The amount cannot be negative.'))

    def _check_ready(self):
        self.ensure_one()
        if not self.move_id:
            raise UserError(_('Select a customer invoice before preparing/submitting.'))
        if self.move_id.move_type not in ('out_invoice', 'out_refund'):
            raise UserError(_('Only customer invoices/refunds can be sent to Chorus Pro.'))
        if not self.engagement_code:
            raise UserError(_('Set the engagement code (EJ) before preparing/submitting.'))
        if not self.partner_id:
            raise UserError(_('Select a public customer.'))

    def _get_client(self):
        self.ensure_one()
        if not self.connection_id:
            raise UserError(_('Select a Chorus Pro connection.'))
        return self.connection_id._get_client()

    def _log_status(self, status, message, raw_status=None):
        self.ensure_one()
        self.env['chorus.pro.status.log'].create({
            'submission_id': self.id,
            'status': status,
            'chorus_status_raw': raw_status,
            'message': message,
        })

    def _update_invoice_chorus(self):
        for rec in self:
            move = rec.move_id
            if not move:
                continue
            vals = {
                'chorus_submission_id': rec.id,
                'chorus_state': rec.state,
                'chorus_number': rec.chorus_number,
                'chorus_rejection_reason': rec.rejection_reason if rec.state in ('rejected', 'suspended') else False,
                'chorus_last_sync_date': rec.last_sync_date,
            }
            move.sudo().write(vals)

    def action_prepare(self):
        for rec in self:
            if rec.state not in ('draft', 'rejected', 'error', 'suspended'):
                raise UserError(_('Only draft/rejected/error/suspended submissions can be prepared.'))
            rec._check_ready()
            client = rec._get_client()
            payload = client.build_invoice_payload(rec)
            rec.payload = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
            rec.state = 'ready'
            rec.rejection_reason = False
            rec._log_status('ready', _('Submission prepared.'))
            rec.message_post(body=_('Submission prepared for Chorus Pro.'))
            rec._update_invoice_chorus()
        return True

    def action_submit(self):
        for rec in self:
            if rec.state != 'ready':
                raise UserError(_('Only ready submissions can be submitted.'))
            if rec.connection_id.state != 'active':
                raise UserError(_('Activate the Chorus Pro connection first.'))
            rec._check_ready()
            client = rec._get_client()
            try:
                resp = client.submit_invoice(rec)
                chorus_number = (
                    resp.get('numeroFactureCPP')
                    or resp.get('numeroFacture')
                    or resp.get('chorusNumber')
                    or rec.chorus_number
                )
                raw_status = resp.get('statutCourant') or resp.get('statut') or 'DEPOSEE'
                mapped = ChorusProClient.map_status(raw_status) or 'deposited'
                rec.write({
                    'state': mapped if mapped in dict(STATE_SELECTION) else 'deposited',
                    'chorus_number': chorus_number,
                    'chorus_status_raw': str(raw_status),
                    'payload': json.dumps(resp, indent=2, ensure_ascii=False, default=str),
                    'last_sync_date': fields.Datetime.now(),
                    'last_sync_message': _('Submitted to Chorus Pro.'),
                })
                rec._log_status(rec.state, _('Submitted to Chorus Pro. Chorus number: %s') % (rec.chorus_number or '-'), raw_status=str(raw_status))
                rec.message_post(body=_('Submitted to Chorus Pro. Chorus number: %s') % (rec.chorus_number or '-'))
            except Exception as e:
                rec.write({
                    'state': 'error',
                    'last_sync_date': fields.Datetime.now(),
                    'last_sync_message': str(e),
                })
                rec._log_status('error', str(e))
                raise UserError(_('Chorus Pro submission failed: %s') % e)
            rec._update_invoice_chorus()
        return True

    def action_sync_status(self):
        for rec in self:
            rec._sync_status_from_chorus()
        return True

    def _sync_status_from_chorus(self):
        self.ensure_one()
        if not self.chorus_number:
            raise UserError(_('No Chorus Pro number to synchronize.'))
        if self.state in ('draft', 'ready'):
            return
        client = self._get_client()
        try:
            resp = client.fetch_invoice_status(self.chorus_number)
            raw_status = (
                resp.get('statutCourant')
                or resp.get('statut')
                or resp.get('status')
                or resp.get('statutFacture')
            )
            mapped = ChorusProClient.map_status(raw_status)
            reason = (
                resp.get('motifRejet')
                or resp.get('commentaire')
                or resp.get('motif')
                or resp.get('commentaireDestinataire')
                or self.rejection_reason
            )
            vals = {
                'chorus_status_raw': str(raw_status) if raw_status else self.chorus_status_raw,
                'last_sync_date': fields.Datetime.now(),
                'last_sync_message': _('Status synchronized from Chorus Pro.'),
                'payload': json.dumps(resp, indent=2, ensure_ascii=False, default=str),
            }
            if mapped and mapped in dict(STATE_SELECTION):
                vals['state'] = mapped
            if mapped in ('rejected', 'suspended') or vals.get('state') in ('rejected', 'suspended'):
                vals['rejection_reason'] = reason
            elif vals.get('state') not in ('rejected', 'suspended'):
                vals['rejection_reason'] = False
            old_state = self.state
            self.write(vals)
            if old_state != self.state or reason:
                self._log_status(self.state, reason or _('Status synchronized from Chorus Pro.'), raw_status=str(raw_status))
            self.message_post(body=_('Chorus status: %s (%s)') % (self.state, raw_status or '-'))
            self._update_invoice_chorus()
        except Exception as e:
            self.write({
                'last_sync_date': fields.Datetime.now(),
                'last_sync_message': str(e),
            })
            _logger.warning('Chorus Pro sync failed for %s: %s', self.name, e)
            raise

    @api.model
    def _cron_sync_chorus_statuses(self):
        submissions = self.search([
            ('state', 'in', ('deposited', 'in_transit', 'made_available', 'service_done', 'mandated', 'available_to_accountant', 'registered', 'payment_in_progress', 'suspended', 'error')),
            ('chorus_number', '!=', False),
            ('connection_id.active', '=', True),
        ], limit=200)
        for rec in submissions:
            try:
                rec._sync_status_from_chorus()
                self.env.cr.commit()
            except Exception as e:
                self.env.cr.rollback()
                rec.write({'last_sync_message': str(e), 'last_sync_date': fields.Datetime.now()})
                self.env.cr.commit()

    def action_mark_rejected(self):
        for rec in self:
            if rec.state in ('paid',):
                raise UserError(_('Paid submissions cannot be rejected.'))
            rec.state = 'rejected'
            rec.rejection_reason = rec.rejection_reason or _('Rejected by Chorus Pro.')
            rec._log_status('rejected', rec.rejection_reason, raw_status=rec.chorus_status_raw)
            rec.message_post(body=_('Marked as rejected: %s') % rec.rejection_reason)
            rec._update_invoice_chorus()
        return True

    def action_reset_to_draft(self):
        for rec in self:
            rec.state = 'draft'
            rec.rejection_reason = False
            rec._log_status('draft', _('Reset to draft.'))
            rec._update_invoice_chorus()
        return True

# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from .chorus_api import ChorusProClient, DEFAULTS


class ChorusProConnection(models.Model):
    _name = 'chorus.pro.connection'
    _description = 'Chorus Pro Connection'
    _inherit = ['mail.thread']

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company, index=True)
    environment = fields.Selection(
        [('qualification', 'Qualification'), ('production', 'Production')],
        default='qualification', required=True, tracking=True)
    oauth_url = fields.Char(string='PISTE OAuth URL', help='Leave empty to use the default PISTE endpoint for the selected environment.')
    api_base_url = fields.Char(string='Chorus Pro API Base URL', help='Leave empty to use the default API base for the selected environment.')
    submit_path = fields.Char(string='Submit Invoice Path', default='/cpro/factures/v1/deposer/facture', help='Path appended to API base URL for invoice submission.')
    status_path = fields.Char(string='Consult Status Path', default='/cpro/factures/v1/consulter/facture', help='Path appended to API base URL for status consultation.')
    client_id = fields.Char(string='PISTE Client ID', groups='chorus_pro_bridge.group_chorusprobri_manager')
    client_secret = fields.Char(string='PISTE Client Secret', groups='chorus_pro_bridge.group_chorusprobri_manager')
    technical_login = fields.Char(string='Technical Login', groups='chorus_pro_bridge.group_chorusprobri_manager')
    technical_password = fields.Char(string='Technical Password', groups='chorus_pro_bridge.group_chorusprobri_manager')
    active = fields.Boolean(default=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('active', 'Active'), ('error', 'Error')],
        default='draft', tracking=True)
    last_test_date = fields.Datetime(readonly=True)
    last_test_message = fields.Text(readonly=True)
    submission_ids = fields.One2many('chorus.pro.submission', 'connection_id')

    @api.onchange('environment')
    def _onchange_environment(self):
        for rec in self:
            defaults = DEFAULTS.get(rec.environment or 'qualification', DEFAULTS['qualification'])
            if not rec.oauth_url:
                rec.oauth_url = defaults['oauth_url']
            if not rec.api_base_url:
                rec.api_base_url = defaults['api_base_url']
            if not rec.submit_path:
                rec.submit_path = '/cpro/factures/v1/deposer/facture'
            if not rec.status_path:
                rec.status_path = '/cpro/factures/v1/consulter/facture'

    def _get_client(self):
        self.ensure_one()
        return ChorusProClient(self)

    def action_activate(self):
        for rec in self:
            if not rec.client_id or not rec.client_secret:
                raise UserError(_('Set PISTE client ID and client secret before activating.'))
            rec.state = 'active'
            rec.message_post(body=_('Chorus Pro connection activated.'))
        return True

    def action_test_connection(self):
        for rec in self:
            try:
                client = rec._get_client()
                result = client.test_connection()
                rec.write({
                    'state': 'active',
                    'last_test_date': fields.Datetime.now(),
                    'last_test_message': _('Connection successful. Token received (%s).') % result.get('token_preview', 'ok'),
                })
                rec.message_post(body=rec.last_test_message)
            except Exception as e:
                rec.write({
                    'state': 'error',
                    'last_test_date': fields.Datetime.now(),
                    'last_test_message': str(e),
                })
                raise UserError(_('Chorus Pro connection test failed: %s') % e)
        return True

    def action_reset_to_draft(self):
        self.write({'state': 'draft'})

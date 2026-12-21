# -*- coding: utf-8 -*-
"""Lightweight Chorus Pro / PISTE API client using stdlib urllib.

Endpoints and payloads are configurable because Chorus Pro environments and
contracts evolve. Defaults target the common PISTE/Chorus Pro AIFE layout;
validate against your PISTE sandbox before production use.
"""
import base64
import json
import logging
import ssl
import urllib.error
import urllib.parse
import urllib.request

_logger = logging.getLogger(__name__)

DEFAULTS = {
    'qualification': {
        'oauth_url': 'https://sandbox-oauth.piste.gouv.fr/api/oauth/token',
        'api_base_url': 'https://sandbox-api.piste.gouv.fr',
    },
    'production': {
        'oauth_url': 'https://oauth.piste.gouv.fr/api/oauth/token',
        'api_base_url': 'https://api.piste.gouv.fr',
    },
}

# Official CPPStatut invoice status codes (FEN1200A / CPPStatut_V1_18.xsd)
# 01 D?pos?e, 02 En cours d'acheminement, 03 Mise ? disposition du destinataire,
# 04 Rejet?e (erreur donn?es acheminement), 05 Rejet?e (autre motif),
# 06 Suspendue, 07 Service fait, 08 Mandat?e/DP valid?e,
# 09 Mise ? disposition du comptable, 10 Comptabilis?e, 11 Mise en paiement, 12 Compl?t?e.
STATUS_MAP = {
    '01': 'deposited',
    '02': 'in_transit',
    '03': 'made_available',
    '04': 'rejected',
    '05': 'rejected',
    '06': 'suspended',
    '07': 'service_done',
    '08': 'mandated',
    '09': 'available_to_accountant',
    '10': 'registered',
    '11': 'payment_in_progress',
    '12': 'completed',
    # Label variants
    'DEPOSEE': 'deposited',
    'EN_COURS_D_ACHEMINEMENT': 'in_transit',
    'MISE_A_DISPOSITION': 'made_available',
    'MISE_A_DISPOSITION_DESTINATAIRE': 'made_available',
    'MISE_A_DISPOSITION_DU_DESTINATAIRE': 'made_available',
    'REJETEE': 'rejected',
    'SUSPENDUE': 'suspended',
    'SERVICE_FAIT': 'service_done',
    'MANDATEE': 'mandated',
    'MISE_A_DISPOSITION_COMPTABLE': 'available_to_accountant',
    'MISE_A_DISPOSITION_DU_COMPTABLE': 'available_to_accountant',
    'COMPTABILISEE': 'registered',
    'MISE_EN_PAIEMENT': 'payment_in_progress',
    'COMPLETEE': 'completed',
}


class ChorusApiError(Exception):
    pass


class ChorusProClient:
    def __init__(self, connection):
        self.connection = connection
        env = connection.environment or 'qualification'
        defaults = DEFAULTS.get(env, DEFAULTS['qualification'])
        self.oauth_url = (connection.oauth_url or defaults['oauth_url']).strip()
        self.api_base_url = (connection.api_base_url or defaults['api_base_url']).rstrip('/')
        self.submit_path = (connection.submit_path or '/cpro/factures/v1/deposer/facture').strip()
        self.status_path = (connection.status_path or '/cpro/factures/v1/consulter/facture').strip()
        self.client_id = (connection.client_id or '').strip()
        self.client_secret = (connection.client_secret or '').strip()
        self.technical_login = (connection.technical_login or '').strip()
        self.technical_password = (connection.technical_password or '').strip()
        self.timeout = 30
        self.verify_ssl = True

    def _request(self, url, method='GET', data=None, headers=None, form_encoded=False):
        headers = dict(headers or {})
        body = None
        if data is not None:
            if form_encoded:
                body = urllib.parse.urlencode(data).encode('utf-8')
                headers.setdefault('Content-Type', 'application/x-www-form-urlencoded')
            else:
                body = json.dumps(data).encode('utf-8')
                headers.setdefault('Content-Type', 'application/json')
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        context = ssl.create_default_context()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=context) as resp:
                raw = resp.read().decode('utf-8')
                ctype = resp.headers.get('Content-Type', '')
                if 'json' in ctype or raw.strip().startswith('{') or raw.strip().startswith('['):
                    return json.loads(raw) if raw else {}
                return {'raw': raw}
        except urllib.error.HTTPError as e:
            raw = e.read().decode('utf-8', errors='replace')
            try:
                payload = json.loads(raw)
            except Exception:
                payload = {'raw': raw}
            raise ChorusApiError(f'HTTP {e.code} {url}: {payload}')
        except urllib.error.URLError as e:
            raise ChorusApiError(f'Connection error {url}: {e}')

    def get_access_token(self):
        if not self.client_id or not self.client_secret:
            raise ChorusApiError('Missing PISTE client_id/client_secret.')
        basic = base64.b64encode(f'{self.client_id}:{self.client_secret}'.encode('utf-8')).decode('ascii')
        headers = {'Authorization': f'Basic {basic}'}
        data = {'grant_type': 'client_credentials', 'scope': 'openid'}
        resp = self._request(self.oauth_url, method='POST', data=data, headers=headers, form_encoded=True)
        token = resp.get('access_token')
        if not token:
            raise ChorusApiError(f'No access_token in OAuth response: {resp}')
        return token

    def _auth_headers(self):
        token = self.get_access_token()
        headers = {'Authorization': f'Bearer {token}'}
        # Official PISTE/API doc: cpro-account = base64(logintechnique:password)
        if self.technical_login:
            pwd = self.technical_password or ''
            account = f'{self.technical_login}:{pwd}'
            headers['cpro-account'] = base64.b64encode(account.encode('utf-8')).decode('ascii')
        return headers

    def test_connection(self):
        token = self.get_access_token()
        return {'ok': True, 'token_preview': token[:12] + '...'}

    def build_invoice_payload(self, submission):
        move = submission.move_id
        partner = submission.partner_id or move.partner_id
        company = submission.company_id
        lines = []
        for line in move.invoice_line_ids.filtered(lambda l: not l.display_type):
            lines.append({
                'designation': line.name or line.product_id.display_name or '',
                'quantite': line.quantity,
                'prixUnitaire': line.price_unit,
                'montantHt': line.price_subtotal,
                'montantTva': line.price_total - line.price_subtotal,
                'tauxTva': ','.join(str(t.amount) for t in line.tax_ids) or '0',
            })
        payload = {
            'idUtilisateurCourant': self.technical_login or False,
            'numeroFactureSaisi': move.name or submission.name,
            'numeroMarche': submission.market_number or '',
            'numeroEngagement': submission.engagement_code or '',
            'codeServiceExecutant': submission.service_code or '',
            'montantHt': move.amount_untaxed,
            'montantTtc': move.amount_total,
            'montantTva': move.amount_tax,
            'devise': move.currency_id.name,
            'dateFacture': move.invoice_date.isoformat() if move.invoice_date else False,
            'dateEcheance': move.invoice_date_due.isoformat() if move.invoice_date_due else False,
            'destinataireCode': submission.recipient_code or partner.chorus_recipient_code or '',
            'fournisseurSiret': getattr(company.partner_id, 'siret', '') or '',
            'clientSiret': getattr(partner, 'siret', '') or '',
            'commentaire': submission.comment or '',
            'lignes': lines,
        }
        return payload

    def submit_invoice(self, submission):
        """Submit invoice to Chorus Pro. Returns dict with chorus number/reference/status."""
        payload = self.build_invoice_payload(submission)
        headers = self._auth_headers()
        path = self.submit_path if self.submit_path.startswith('/') else '/' + self.submit_path
        url = f'{self.api_base_url}{path}'
        resp = self._request(url, method='POST', data=payload, headers=headers)
        return resp

    def fetch_invoice_status(self, chorus_number):
        headers = self._auth_headers()
        path = self.status_path if self.status_path.startswith('/') else '/' + self.status_path
        url = f'{self.api_base_url}{path}'
        payload = {'numeroFactureCPP': chorus_number}
        resp = self._request(url, method='POST', data=payload, headers=headers)
        return resp

    @staticmethod
    def map_status(raw_status):
        if not raw_status:
            return False
        key = str(raw_status).strip().upper().replace(' ', '_')
        return STATUS_MAP.get(key, False)

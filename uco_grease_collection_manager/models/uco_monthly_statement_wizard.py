# -*- coding: utf-8 -*-
"""Relevé mensuel client — ``uco.monthly.statement.wizard``.

Wizard transitoire (contrat et/ou partenaire + période) déclenchant
le rapport QWeb ``action_uco_monthly_statement_report``. Le détail
du relevé est calculé par ``get_statement_data()`` : enlèvements
validés du contrat sur la période (base ``validated_at``), synthèse
par contrat (achat et service en colonnes séparées) et contrôle
détail = synthèse.
"""

from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _default_date_from():
    return fields.Date.today().replace(day=1)


def _default_date_to():
    today = fields.Date.today()
    return (today.replace(day=28) + timedelta(days=4)
            ).replace(day=1) - timedelta(days=1)


class UcoMonthlyStatementWizard(models.TransientModel):
    _name = 'uco.monthly.statement.wizard'
    _description = 'Relevé mensuel d\'enlèvements (wizard)'

    contract_id = fields.Many2one(
        'uco.contract', string='Contrat', ondelete='restrict',
        check_company=True)
    partner_id = fields.Many2one(
        'res.partner', string='Partenaire (producteur)',
        ondelete='restrict', check_company=True)
    date_from = fields.Date(
        string='Du', required=True, default=_default_date_from)
    date_to = fields.Date(
        string='Au', required=True, default=_default_date_to)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True,
        default=lambda self: self.env.company, ondelete='restrict')

    @api.constrains('date_from', 'date_to')
    def _constrains_period(self):
        for wizard in self:
            if wizard.date_from and wizard.date_to \
                    and wizard.date_to < wizard.date_from:
                raise ValidationError(_(
                    'La date de fin %(to)s est antérieure à la date '
                    'de début %(from)s du relevé.',
                    to=wizard.date_to, **{'from': wizard.date_from}))

    def _statement_contracts(self):
        """Contrats du périmètre : le contrat choisi, sinon tous les
        contrats actifs du partenaire pour la société du wizard."""
        self.ensure_one()
        if self.contract_id:
            return self.contract_id
        if not self.partner_id:
            return self.env['uco.contract']
        return self.env['uco.contract'].search([
            ('partner_id', '=', self.partner_id.id),
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'active'),
        ], order='id')

    def get_statement_data(self):
        """Données du relevé (synthèse par contrat + détail).

        Retourne un dict consommable par le rapport QWeb : par
        contrat, litres validés, montants achat/service séparés,
        prix moyens appliqués, et le détail des enlèvements validés
        de la période triés par date de validation. Le détail somme
        exactement sur la synthèse (contrôle §7.5).
        """
        self.ensure_one()
        start_dt = datetime.combine(self.date_from or _default_date_from(),
                                     time.min)
        end_dt = datetime.combine(
            (self.date_to or _default_date_to()) + timedelta(days=1),
            time.min)
        contracts_data = []
        total_litres = 0.0
        total_purchase = 0.0
        total_service = 0.0
        for contract in self._statement_contracts():
            pickups = self.env['uco.pickup'].search([
                ('contract_id', '=', contract.id),
                ('company_id', '=', self.company_id.id),
                ('state', '=', 'validated'),
                ('validated_at', '>=', start_dt),
                ('validated_at', '<', end_dt),
            ], order='validated_at, id')
            detail = []
            litres = 0.0
            purchase = 0.0
            service = 0.0
            for pickup in pickups:
                codes = ', '.join(
                    line.container_id.code
                    for line in pickup.pickup_line_ids
                    if line.accepted_litres > 0
                    and line.container_id.code)
                detail.append({
                    'pickup': pickup,
                    'name': pickup.name or '',
                    'validated_at': pickup.validated_at,
                    'litres': pickup.total_validated_litres or 0.0,
                    'effective_buy_price_per_litre':
                        pickup.effective_buy_price_per_litre or 0.0,
                    'purchase_amount': pickup.purchase_amount or 0.0,
                    'service_amount': pickup.service_amount or 0.0,
                    'container_codes': codes,
                })
                litres += pickup.total_validated_litres or 0.0
                purchase += pickup.purchase_amount or 0.0
                service += pickup.service_amount or 0.0
            contracts_data.append({
                'contract': contract,
                'name': contract.name or '',
                'mode': contract.mode or '',
                'litres': litres,
                'purchase_amount': purchase,
                'service_amount': service,
                'avg_buy_price_per_litre':
                    (purchase / litres) if litres > 0 else 0.0,
                'avg_service_price_per_litre':
                    (service / litres) if litres > 0 else 0.0,
                'pickups': detail,
            })
            total_litres += litres
            total_purchase += purchase
            total_service += service
        partner = self.partner_id or (
            self.contract_id.partner_id if self.contract_id
            else self.env['res.partner'])
        return {
            'date_from': self.date_from,
            'date_to': self.date_to,
            'company_id': self.company_id,
            'partner_id': partner,
            'contracts': contracts_data,
            'total_litres': total_litres,
            'total_purchase_amount': total_purchase,
            'total_service_amount': total_service,
        }

    def action_print(self):
        self.ensure_one()
        if not self.contract_id and not self.partner_id:
            raise UserError(_(
                'Relevé mensuel : choisissez un contrat ou un '
                'partenaire avant d\'imprimer.'))
        if self.date_from and self.date_to \
                and self.date_to < self.date_from:
            raise UserError(_(
                'Relevé mensuel : la période est invalide (fin '
                'antérieure au début).'))
        report = self.env.ref(
            'uco_grease_collection_manager.'
            'action_uco_monthly_statement_report',
            raise_if_not_found=False)
        if not report:
            raise UserError(_(
                'Rapport « Relevé mensuel » introuvable : le module '
                'n\'est pas entièrement installé.'))
        # config=False: skip the document-layout configurator redirect
        # (report_action would otherwise open the layout wizard when
        # the company layout is not configured yet).
        return report.report_action(self, config=False)

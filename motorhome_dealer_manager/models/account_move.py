# -*- coding: utf-8 -*-
"""Minimal technical extension of account.move (spec section 5.9).

Only two technical fields link an invoice to a storage contract and its
billing month. The (contract, month) pair is unique in SQL; PostgreSQL
allows several NULL pairs so ordinary invoices are unaffected.
"""
import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

BILLING_MONTH_RE = re.compile(r'^[0-9]{4}-(0[1-9]|1[0-2])$')

class AccountMove(models.Model):
    _inherit = 'account.move'

    storage_contract_id = fields.Many2one(
        comodel_name='motorhome.storage.contract',
        string='Storage Contract', ondelete='set null', index=True,
        check_company=True,
        help='Storage contract billed by this invoice (Motorhome).')
    storage_billing_month = fields.Char(
        string='Storage Billing Month', size=7,
        help='Billing month YYYY-MM of the storage invoice.')

    _storage_contract_month_unique = models.Constraint(
        'unique(storage_contract_id, storage_billing_month)',
        'Une facture de gardiennage existe déjà pour ce contrat et ce mois.',
    )

    @api.constrains('storage_contract_id', 'storage_billing_month')
    def _constrains_storage_billing_pair(self):
        for move in self:
            contract = move.storage_contract_id
            month = move.storage_billing_month
            if bool(contract) != bool(month):
                raise ValidationError(_(
                    'The storage contract and the storage billing month '
                    'must be set together.'))
            if month and not BILLING_MONTH_RE.match(month):
                raise ValidationError(_(
                    'The storage billing month must use format YYYY-MM.'))

    @api.model
    def _motorhome_get_sale_journal(self, company):
        """Return the first sale journal of ``company`` (by id)."""
        journal = self.env['account.journal'].search(
            [('type', '=', 'sale'), ('company_id', '=', company.id)],
            order='id', limit=1)
        if not journal:
            raise ValidationError(_(
                'No sale journal configured for company %s. Please '
                'create one before generating Motorhome invoices.',
                company.display_name))
        return journal

    @api.model
    def _motorhome_resolve_income_account(self, product, company):
        """Resolve the income account (spec section 7.6), first match wins.

        1. Product property account, 2. product category account,
        3. company Motorhome income account. Otherwise ValidationError.
        The caller adds the offending line context when needed.
        """
        if product:
            product_co = product.with_company(company)
            if product_co.property_account_income_id:
                return product_co.property_account_income_id
            category = product_co.categ_id
            if category and category.property_account_income_categ_id:
                return category.property_account_income_categ_id
        if company.motorhome_income_account_id:
            return company.motorhome_income_account_id
        raise ValidationError(_(
            'Configurez un compte de revenu sur le produit ou dans la société'))

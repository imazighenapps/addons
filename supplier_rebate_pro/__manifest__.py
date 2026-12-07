# -*- coding: utf-8 -*-
{
    'name': 'Supplier Rebate Pro',
    'version': '19.0.0.1.0.0',
    'summary': 'Track supplier rebate agreements by tiers, accrue monthly/quarterly/annual rebates from posted vendor bills and post the accrual journal entry.',
    'description': '''Supplier Rebate Pro - Rebate accruals from vendor bills
===========================================================
Year-end supplier rebates are real money, yet most companies only discover
them when the supplier sends the credit note - or never. Supplier Rebate
Pro makes rebate conditions part of Odoo: define tiered agreements per
supplier, accrue the rebate automatically from posted vendor bills for
every period, and post the accrual journal entry.

* Tiered rebate agreements per supplier (rate by purchase threshold).
* Monthly, quarterly or annual accrual periods.
* Automatic base computation from posted vendor bills (untaxed).
* Applicable tier resolved automatically from the period purchases.
* One-click accrual journal entry (receivable debit / income credit).
* Accrual history per supplier and per agreement.
* Multi-company isolation. No external service.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Inventory/Purchase',
    'license': 'OPL-1',
    'price': 129.0,
    'currency': 'EUR',
    'depends': ['base', 'purchase', 'account'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/supplier_rebate_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}

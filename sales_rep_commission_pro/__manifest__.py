# -*- coding: utf-8 -*-
{
    'name': 'Sales Rep Commission Pro',
    'version': '18.0.1.0.0',
    'summary': 'Compute salesperson commissions from posted invoices with per-customer, per-product and per-category rules, validated period runs and refund clawback.',
    'description': '''Sales Rep Commission Pro - Commissions from posted invoices
=========================================================
Stop computing commissions in spreadsheets at month-end. Sales
Commission Pro derives them from the invoices already posted in Odoo:
define rates per salesperson, customer, product or category, compute a
period run in one click, validate it, then pay it.

* Rules per salesperson, with optional customer / product / category scope.
* Most specific rule wins (customer + product over general rate).
* Run computation from posted customer invoices of the period.
* Refunds included as negative commissions (automatic clawback).
* Validation workflow: draft, validated, paid.
* Transparent detail per invoice line: base, rate, commission.
* Multi-company isolation. No external service.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Sales/Sales',
    'license': 'OPL-1',
    'price': 99.0,
    'currency': 'EUR',
    'depends': ['base', 'sale_management', 'account'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/sales_commission_views.xml',
        'views/report_commission_statement.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}

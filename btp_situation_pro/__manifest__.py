# -*- coding: utf-8 -*-
{
    'name': 'BTP Progress Billing Pro',
    'version': '18.0.1.0.0',
    'summary': 'Construction progress billings (situations de travaux) from DPGF contract lines: cumulative quantities, guarantee retention, advance deduction and automatic customer invoice.',
    'description': '''BTP Progress Billing Pro - Progress billings and guarantee retention
======================================================================
Construction contracts are not invoiced like standard sales orders.
Every month, the progress billing (situation de travaux) measures the
cumulative executed quantities against the contract price schedule
(DPGF), deducts the guarantee retention and any advance already paid,
and produces the amount really due. BTP Progress Billing Pro automates
exactly that, from the contract lines to the customer invoice.

* Contracts with DPGF lines (quantities, units, unit prices, taxes).
* Progress billings generated from the contract lines in one click.
* Cumulative quantities carried over from the previous situation.
* Guarantee retention rate per contract applied automatically.
* Advance deduction field for advances already paid.
* Net amount computed, then customer invoice created automatically.
* Validation guards against decreasing cumulative quantities.
* Multi-company isolation. No external service.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 129.0,
    'currency': 'EUR',
    'depends': ['base', 'account', 'sale_management'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/btp_situation_views.xml',
        'views/report_btp_situation.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}

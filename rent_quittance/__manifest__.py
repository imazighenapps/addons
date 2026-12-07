# -*- coding: utf-8 -*-
{
    'name': 'Rent Quittance Pro',
    'version': '18.0.1.0.0',
    'summary': 'Rental leases and monthly rent receipts (quittances): rent and charges, due dates, printable receipts, payment tracking and automatic customer invoices.',
    'description': '''Rent Quittance Pro - Leases and monthly rent receipts
======================================================
Issuing rent receipts every month, tracking who paid, and chasing
late payments should not depend on spreadsheets and word processors.
Rent Quittance Pro manages leases and their monthly quittances:
rent and charges provisions, due dates with overdue highlighting,
printable receipts, payment tracking and automatic customer invoices.

* Lease register: tenant, property, rent, charges, deposit, due day.
* Monthly receipts generated from the lease in one click.
* Draft, issued and paid workflow with payment method tracking.
* Overdue receipts highlighted automatically.
* Printable rent receipt (quittance) report per period.
* Customer invoice generated from any receipt.
* SEPA mandate reference stored on the lease for direct debits.
* Multi-company isolation. No external service.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Accounting/Accounting',
    'license': 'OPL-1',
    'price': 129.0,
    'currency': 'EUR',
    'depends': ['base', 'account'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/rent_quittance_views.xml',
        'views/report_rent_receipt.xml',
        'data/cron.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}

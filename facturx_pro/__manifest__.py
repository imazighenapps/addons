# -*- coding: utf-8 -*-
{
    'name': 'Factur-X Pro',
    'version': '19.0.0.1.0.0',
    'summary': 'Generate and attach Factur-X (CII/EN16931) XML to customer invoices with compliance checks.',
    'description': '''Factur-X Pro - E-invoice XML for Odoo invoices
==============================================
Generate a Factur-X / CII (EN 16931 profile) XML file from posted customer
invoices and refunds. The module checks required data (company VAT, customer
address, dates, lines) before generation, stores the XML as an attachment,
and lets users download it.

* Generate Factur-X XML from posted customer invoices and refunds.
* Compliance checks with explicit missing-field feedback.
* XML attachment stored on the invoice (download anytime).
* Works with standard Odoo Accounting (Community/Enterprise).
* No external service, no dependency beyond Accounting.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Accounting/Accounting',
    'license': 'OPL-1',
    'price': 99.0,
    'currency': 'EUR',
    'depends': ['account'],
    'data': [
        'views/account_move_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}


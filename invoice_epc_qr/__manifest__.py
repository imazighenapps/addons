# -*- coding: utf-8 -*-
{
    'name': 'Invoice EPC QR (SEPA)',
    'version': '19.0.0.1.0.0',
    'summary': 'Add a SEPA EPC QR code on customer invoices so customers can pay by scanning with their banking app.',
    'description': '''Invoice EPC QR (SEPA)
=====================
Make invoice payments easier by printing a SEPA EPC QR code on customer invoices.

* Computes an EPC (SCT) QR payload from invoice data.
* Uses the recipient bank account (IBAN/BIC) set on the invoice.
* Displays QR code and payment details on the printed invoice PDF.
* Works for EUR customer invoices with a residual amount.
* No external service, no IAP.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Accounting/Accounting',
    'license': 'OPL-1',
    'price': 49.0,
    'currency': 'EUR',
    'depends': ['account'],
    'data': [
        'views/report_invoice.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}


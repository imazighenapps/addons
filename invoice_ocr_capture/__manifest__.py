# -*- coding: utf-8 -*-
{
    'name': 'Invoice OCR Capture Pro',
    'version': '18.0.1.0.0',
    'summary': 'Capture supplier invoices by OCR/AI extraction (your own provider API key), validate the data, match the supplier, check duplicates and create the draft vendor bill.',
    'description': '''Invoice OCR Capture Pro - Supplier invoice capture by AI extraction
======================================================================
Typing supplier invoices line by line is slow and error-prone.
Invoice OCR Capture Pro photographs the document into structured data:
attach the invoice scan, let your configured vision provider extract
supplier, number, dates, amounts and lines, review and correct
everything on one screen, then create the draft vendor bill in Odoo.

* Provider configuration (OpenAI-compatible endpoint, your own API key).
* Extraction of supplier, VAT, dates, currency, amounts and lines.
* Supplier matching by VAT/name, with partner creation on demand.
* Duplicate-invoice guard by supplier + invoice number.
* Draft vendor bill generated from the validated extraction.
* Raw provider response kept for audit. Errors shown on the capture.
* Multi-company isolation. Provider cost stays with the client.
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
        'views/invoice_ocr_views.xml',
    ],
    'demo': ['demo/demo.xml'],
    'assets': {
        'web.assets_backend': [
            'invoice_ocr_capture/static/src/js/ocr_validation.js',
            'invoice_ocr_capture/static/src/components/ocr_validation.xml',
        ],
    },
    'images': [
        'static/description/banner.png',
        'static/description/screenshot_01_capture.png',
        'static/description/screenshot_02_captures.png',
        'static/description/screenshot_03_provider.png',
        'static/description/screenshot_04_bill.png',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}

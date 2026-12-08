# -*- coding: utf-8 -*-
{
    'name': 'Document Shredding Manager',
    'version': '18.0.1.0.0',
    'summary': 'Secure document collection, sealed-container tracking, destruction batches and certificates for shredding service providers.',
    'description': '''Document Shredding Manager - sealed collections with certificate trail
=========================================================================
Document Shredding Manager runs the full service cycle for companies
that collect confidential documents from client sites and destroy
them: service points, locked containers, collection rounds,
sealed-container handovers, destruction batches and certificates.

* Service points per client site: schedule (weekly, biweekly or
  monthly), access notes, seal requirement at pickup.
* Container fleet by type (console, bin, sack frame) with a unique
  code per company and a tracked seal number.
* Service contracts with per-type rental and collection pricing;
  monthly invoicing is generated automatically (draft invoices).
* Collection rounds by date and driver, with sealed container lines
  (seal out / seal in), bag counts and weights.
* Seal mismatches are flagged on the collection and block the
  certificate until the exception is resolved.
* Destruction batches group received collections; certificates are
  generated per client from a batch, with the destruction method
  recorded as free text by the operator.
* Daily crons generate due collections, alert on batches waiting
  too long for destruction, and invoice the previous month.
* OWL dashboard: today collections, overdue, seal alerts, pending
  batches, monthly revenue and 14-day activity.
* Demo data included. Multi-company isolation, role-based access.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 139.0,
    'currency': 'EUR',
    'depends': ['base', 'account', 'mail', 'web'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/shred_data.xml',
        'views/shred_views.xml',
        'views/report_shred.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'document_shredding_manager/static/src/js/shred_dashboard.js',
            'document_shredding_manager/static/src/components/shred_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_collections.png',
        'static/description/screenshot_03_container.png',
        'static/description/screenshot_04_contract.png',
        'static/description/screenshot_05_route.png',
        'static/description/screenshot_06_certificate.png',
        'static/description/screenshot_07_manifest_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

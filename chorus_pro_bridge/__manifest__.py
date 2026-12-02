# -*- coding: utf-8 -*-
{
    'name': 'Chorus Pro Bridge',
    'version': '18.0.2.0.0',
    'summary': 'Send and track Chorus Pro invoices from Odoo with PISTE API sync, detailed statuses, and rejection reasons.',
    'description': """Chorus Pro Bridge - PISTE API integration
========================================
Send French public-sector invoices to Chorus Pro through the PISTE API,
track their lifecycle automatically, and surface rejection reasons on the
invoice.

* PISTE/Chorus Pro connection per company (qualification/production).
* OAuth2 token handling and connection test.
* Submit customer invoices to Chorus Pro from Odoo.
* Automatic status synchronization (cron) with detailed Chorus statuses:
  deposited, made available, service done, mandated, registered,
  payment in progress, rejected, suspended, paid.
* Rejection reason/comment stored on submission and visible on invoice.
* Engagement code and service code on partner and invoice, transmitted
  to Chorus Pro.
* Status history log and chatter traceability.
* Works alongside Odoo native e-invoicing for private customers.
* No external Python dependency (uses urllib).""",
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Accounting/Invoicing',
    'license': 'OPL-1',
    'price': 149.0,
    'currency': 'EUR',
    'depends': ['base', 'mail', 'account'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/sequence.xml',
        'data/ir_cron.xml',
        'views/chorus_connection_views.xml',
        'views/chorus_submission_views.xml',
        'views/account_move_views.xml',
        'views/res_partner_views.xml',
        'views/menus.xml',
    ],
    'images': ['static/description/banner.png', 'static/description/01_connection_list.png', 'static/description/02_connection_form.png', 'static/description/03_submissions_list.png', 'static/description/04_submission_form.png', 'static/description/05_submission_history.png', 'static/description/06_invoice_chorus_tab.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}

# -*- coding: utf-8 -*-
{
    'name': 'Quote Win/Loss Tracker',
    'version': '19.0.0.1.0.0',
    'summary': 'Track quotation lost reasons, follow-up dates and win/loss analysis to improve sales conversion.',
    'description': '''Quote Win/Loss Tracker
======================
Know why quotations are lost and follow up at the right time.

* Lost reason on quotations (configurable reasons).
* Lost note and lost date.
* Next follow-up date and quick action.
* Win/Loss status (Open / Won / Lost).
* Filters and group-by for lost reasons and follow-up.
* Analysis menu (list/pivot/graph) for conversion tracking.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Sales/Sales',
    'license': 'OPL-1',
    'price': 59.0,
    'currency': 'EUR',
    'depends': ['sale_management'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/quote_winloss_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}



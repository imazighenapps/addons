# -*- coding: utf-8 -*-
{
    'name': 'Prepaid & Deferred Accruals Pro',
    'version': '19.0.0.1.0.0',
    'summary': 'Spread prepaid expenses (CCA) and deferred income (PCA) automatically month by month with prorata temporis schedules and one-click journal posting.',
    'description': '''Prepaid & Deferred Accruals Pro - CCA / PCA automation
===========================================================
Month-end closing should not depend on manual journal entries written
from memory. Prepaid & Deferred Accruals Pro spreads expenses and income
over their periods automatically: prorata temporis monthly schedule,
then one-click posting of each period journal entry.

* Prepaid expenses (CCA) and deferred income (PCA) in one module.
* Automatic monthly schedule, prorata temporis by days.
* Rounding adjustment on the last period (schedule always sums exactly).
* Post next period or post all due periods in one click.
* Balanced journal entry per period (P&L vs balance-sheet account).
* Posted amount tracking, closed entries, multi-company isolation.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Accounting/Accounting',
    'license': 'OPL-1',
    'price': 109.0,
    'currency': 'EUR',
    'depends': ['base', 'account'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/prepaid_deferred_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}

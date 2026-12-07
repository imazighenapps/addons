# -*- coding: utf-8 -*-
{
    'name': 'Tender Tracker',
    'version': '18.0.1.0.0',
    'summary': 'Track calls for tenders with submission deadlines, document checklists, days-left alerts and win/loss outcomes.',
    'description': '''Tender Tracker - Calls for tenders, deadlines and submission checklists
==========================================================================
Missing a submission deadline loses the contract before it starts.
Tender Tracker centralises every call for tenders in Odoo: reference,
contracting authority, estimated amount, question and submission
deadlines with a live days-left counter, a submission checklist
(DPGF, administrative documents, certificates) and document storage.

* Tender register with authority, reference and estimated amount.
* Submission and questions deadlines with days-left counter.
* Standard submission checklist generated in one click.
* Documents attached directly to the tender.
* Outcomes tracked: submitted, won, lost, cancelled.
* Filters for open and closing-soon tenders. Multi-company.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 79.0,
    'currency': 'EUR',
    'depends': ['base', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/tender_views.xml',
        'data/cron.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'auto_install': False,
}

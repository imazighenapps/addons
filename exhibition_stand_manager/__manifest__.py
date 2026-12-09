# -*- coding: utf-8 -*-
{
    'name': 'Exhibition Stand Manager',
    'version': '19.0.1.0.0',
    'summary': 'Stands réutilisables, caisses quantifiées et scellées, '
               'salons à fenêtres imposées, déploiements à gates durs '
               '(colisage, checklist, réception déclarée signée, avaries), '
               'services facturés et tableau de bord OWL.',
    'description': """
Exhibition Stand Manager
========================
Manage reusable exhibition stands for stand builders: stand elements,
quantified and sealed transport cases, trade shows with organizer-imposed
mounting/dismantling windows, and one deployment per stand x show with a
locked workflow.

* Packing completeness gate: a deployment cannot be marked packed while
  any required element quantity is missing from its selected cases.
* Assembly gate: mandatory mounting checklist steps must be checked
  before the stand can be marked assembled.
* Reception gate: go-live requires a complete declared reception
  (client representative name, crew leader, server timestamp).  This is
  a entered declaration, not an electronic signature.
* Closing gate (managers only): open return damage blocks closing;
  damage lines carry photos, repair cost and treatment tracking.
* Billable service lines invoiced, idempotently, as one draft invoice
  to the stand owner client, from the assembled state onwards.
* OWL supervision dashboard and three daily activity-alert crons
  (mounting windows J-7/J-2/overdue, unreturned cases after 48 h,
  stand/case state synchronisation).

No hall plans, no ticketing, no lead management, no e-signature claim,
no regulatory certification: checklists are steps entered by the crew.
Multi-company. Demo data included.
""",
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services',
    'license': 'OPL-1',
    'price': 129.0,
    'currency': 'EUR',
    'depends': ['base', 'mail', 'product', 'account', 'web'],
    # Loading order is contractual: sequences/crons first, then the
    # report before the views that reference it, then the dashboard
    # client view before the menus.
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/exhibition_data.xml',
        'report/exhibition_report.xml',
        'views/exhibition_views.xml',
        'views/exhibition_dashboard_views.xml',
        'views/exhibition_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'exhibition_stand_manager/static/src/js/exhibition_dashboard.js',
            'exhibition_stand_manager/static/src/components/exhibition_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_stands.png',
        'static/description/screenshot_03_stand.png',
        'static/description/screenshot_04_deployments.png',
        'static/description/screenshot_05_deployment.png',
        'static/description/screenshot_06_packing_list_pdf.png',
        'static/description/screenshot_07_return_slip_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

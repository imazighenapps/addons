# -*- coding: utf-8 -*-
{
    'name': 'Damage Restoration Manager — Gestion sinistres et restauration',
    'version': '19.0.1.0.0',
    'summary': 'Suivi des sinistres eau, incendie, fumée et moisissure : '
               'visites, matériel de séchage, relevés, approbations, '
               'rapport de fin de chantier et facturation brouillon.',
    'description': """
Damage Restoration Manager — Gestion sinistres et restauration
===============================================================
Transform every claim into a dated, traceable file: client, payer and
loss site, visits, drying equipment placed on site, dated moisture
readings entered by technicians, service lines approved by a manager,
an end-of-job report and a single draft invoice generated from the
approved, not-yet-invoiced lines.

* Restoration jobs with sequential references, urgency, responsible
  user and a locked workflow (intake, assessment, in progress,
  drying, report, closed).
* Closings are blocked while equipment is still on site, without
  dated readings, without a generated report or without at least one
  approved line.
* Equipment fleet with serial numbers; an equipment can be actively
  deployed on one job only.
* Dated moisture readings per placement (values entered by users,
  no scientific drying calculation).
* Manager approval of billable lines; one idempotent draft invoice.
* Daily activity alerts for unassigned emergencies and overdue
  readings, plus an OWL dashboard.

No insurer-specific formats, no estimating library, no e-signature.
Multi-company. Demo data included.
""",
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services',
    'license': 'OPL-1',
    'price': 149.0,
    'currency': 'EUR',
    'depends': ['base', 'mail', 'product', 'account', 'web'],
    # Loading order is contractual: report before the views that
    # reference it, dashboard view before the menus.
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/restoration_data.xml',
        'report/restoration_report.xml',
        'views/restoration_views.xml',
        'views/restoration_dashboard_views.xml',
        'views/restoration_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'damage_restoration_manager/static/src/js/restoration_dashboard.js',
            'damage_restoration_manager/static/src/components/restoration_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_jobs.png',
        'static/description/screenshot_03_job.png',
        'static/description/screenshot_04_placements.png',
        'static/description/screenshot_05_equipment.png',
        'static/description/screenshot_06_visit.png',
        'static/description/screenshot_07_report_pdf.png',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': True,
    'auto_install': False,
}

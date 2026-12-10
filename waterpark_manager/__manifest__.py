# -*- coding: utf-8 -*-
{
    'name': 'Waterpark Manager',
    'version': '19.0.1.0.0',
    'summary': 'Daily operations proof for family waterparks: opening checklists with blocking gates, water quality tests, incidents, maintenance and locked daily closure.',
    'description': """
Waterpark Manager
=================
Daily operating proof for family waterparks and indoor aquatic parks.

* Attraction / basin register with operational status.
* Configurable opening checklist templates and daily executions, with a
  blocking gate: a non-conforming blocking item can never count as open.
* Daily water quality tests with configurable min/max thresholds per
  parameter, out-of-range detection and same-day retest tracking.
* Operator/lifeguard planning assignments with overlap protection.
* Incident register and maintenance orders linked to attractions.
* Locked daily closure validated by the park manager (gates G1-G4),
  PDF checklist sheet and daily park page, OWL dashboard and 4 crons
  (daily generation + activity alerts, no e-mail).

No hard-coded safety or water-quality standard: checklists and thresholds
are fully configurable. Demo thresholds are fictional examples.
""",
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services',
    'license': 'OPL-1',
    'price': 119.0,
    'currency': 'EUR',
    'images': [
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_attractions.png',
        'static/description/screenshot_03_attraction.png',
        'static/description/screenshot_04_checklists.png',
        'static/description/screenshot_05_execution.png',
        'static/description/screenshot_06_checklist_pdf.png',
        'static/description/screenshot_07_water_tests.png',
        'static/description/screenshot_08_daily_closure.png',
        'static/description/screenshot_09_daily_page_pdf.png',
    ],
    'depends': [
        'base',
        'mail',
        'web',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'report/report_checklist_sheet.xml',
        'report/report_daily_page.xml',
        'views/waterpark_attraction_views.xml',
        'views/waterpark_checklist_template_views.xml',
        'views/waterpark_checklist_execution_views.xml',
        'views/waterpark_water_views.xml',
        'views/waterpark_planning_views.xml',
        'views/waterpark_incident_views.xml',
        'views/waterpark_maintenance_views.xml',
        'views/waterpark_daily_closure_views.xml',
        'views/waterpark_dashboard_action.xml',
        'views/waterpark_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'waterpark_manager/static/src/dashboard/waterpark_dashboard.js',
            'waterpark_manager/static/src/dashboard/waterpark_dashboard.xml',
        ],
    },
    'demo': [
        'demo/demo.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

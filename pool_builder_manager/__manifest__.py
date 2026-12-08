# -*- coding: utf-8 -*-
{
    'name': 'Pool Builder Manager Pro',
    'version': '18.0.1.0.0',
    'summary': 'Complete swimming pool construction suite: projects with dimensions and volume, quote lines, payment milestones with reminders, construction stages, commissioning water balance, handover with warranty, invoicing and an OWL dashboard.',
    'description': '''Pool Builder Manager Pro - Swimming pool construction projects
==================================================================
Run a pool building business from the first quote to the final
handover certificate: projects, stages, payments and warranty.

* Pool projects with type, dimensions, computed volume, heating
  and salt system options.
* Quote lines by trade (structure, tiling, equipment, decking,
  extras) with totals and taxes.
* Payment milestones generated at contract signature (deposit,
  structure, handover balance) with automatic reminders.
* Construction stages tracked from excavation to commissioning:
  a pool can only be commissioned when every stage is done.
* Commissioning water balance (pH, chlorine, alkalinity)
  recorded on the handover certificate.
* Handover blocked while a due milestone is unpaid; a built-pool
  registry entry with warranty expiry is created automatically.
* Final invoice generated from the quote lines.
* Printable pool contract/quote and handover certificate (PDF).
* OWL dashboard: projects under construction with stage
  progress, payments due, warranties expiring, revenue.
* Demo data included. Multi-company. Role-based access.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 149.0,
    'currency': 'EUR',
    'depends': ['base', 'account', 'mail', 'web'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/pool_data.xml',
        'views/pool_views.xml',
        'views/report_pool.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'pool_builder_manager/static/src/js/pool_dashboard.js',
            'pool_builder_manager/static/src/components/pool_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_projects.png',
        'static/description/screenshot_03_pool.png',
        'static/description/screenshot_04_project.png',
        'static/description/screenshot_05_stages.png',
        'static/description/screenshot_06_certificate.png',
        'static/description/screenshot_07_contract_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

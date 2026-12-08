# -*- coding: utf-8 -*-
{
    'name': 'Mobility Equipment Rental Manager',
    'version': '19.0.1.0.0',
    'summary': 'Monthly home rental of mobility/medical equipment: tracked deliveries, '
               'maintenance visits, certified decontamination and one-click monthly invoicing.',
    'description': '''
Mobility Equipment Rental Manager - Home Rental, Proven on Paper
==================================================================

Home equipment rental still runs on phone calls and spreadsheets: a
wheelchair delivered without any proof, a concentrator forgotten at a
customer's home for months, a returned bed re-rented without anyone able
to prove it was decontaminated. Every lost month of rent and every lost
unit of the fleet cost money, and hygiene evidence is impossible to show.

Mobility Equipment Rental Manager follows each unit by serial number
through its whole life at home:

* Equipment fleet by unique serial number, with a stock status driven
  only by field documents (delivered, returned, decontaminated).
* Monthly rental contracts per beneficiary, one line per identified
  unit with its monthly price.
* Signed delivery and installation notes at home, with access
  instructions (building code, floor, person present).
* Maintenance, repair and exchange visits with checklist and
  resolution, scheduled per equipment.
* Returns with condition report, then certified decontamination
  certificates: the proof that a unit is clean before re-rental.
* One-click monthly invoicing: a draft invoice per beneficiary and
  period, idempotent, with frozen price snapshots.
* Five scheduled alerts (late deliveries, overdue maintenance,
  contracts ending, equipment aging at a customer) and an OWL
  dashboard for the daily fleet view.

Equipment logistics only: no clinical data, no country reimbursement
rules. Full monthly fee for any month in which the equipment was at
the customer's home (no pro-rating in V1). Multi-company,
Community and Enterprise, no external dependency beyond
base/account/mail/web.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 149.0,
    'currency': 'EUR',
    'depends': [
        'base',
        'account',
        'mail',
        'web',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/sequence.xml',
        'data/product.xml',
        'data/cron.xml',
        'report/mob_reports.xml',
        'views/mob_views.xml',
        'views/mob_dashboard_views.xml',
        'views/mob_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'mobility_equipment_rental_manager/static/src/js/mob_dashboard.js',
            'mobility_equipment_rental_manager/static/src/components/mob_dashboard.xml',
        ],
    },
    'demo': [
        'demo/demo.xml',
    ],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_equipments.png',
        'static/description/screenshot_03_equipment.png',
        'static/description/screenshot_04_contract.png',
        'static/description/screenshot_05_delivery.png',
        'static/description/screenshot_06_delivery_pdf.png',
        'static/description/screenshot_07_decontamination_certificate.png',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}

# -*- coding: utf-8 -*-
{
    'name': 'Camper Rental Manager Pro',
    'version': '19.0.1.0.0',
    'summary': 'Complete campervan and motorhome rental suite: fleet, bookings with double-booking protection, deposits, handover and return inventory checklists with photos, extra-kilometre billing, invoicing, reminders and an OWL dashboard.',
    'description': '''Camper Rental Manager Pro - Campervan & motorhome rental
==========================================================
Run your campervan rental business from hold to final invoice:
fleet files, rental contracts with double-booking protection,
handover and return inventory checklists, extra-kilometre and
damage charges, deposits and invoicing.

* Fleet file per vehicle: berths, layout, water/gas equipment,
  daily and weekly rates, insurance and inspection deadlines.
* Rental contract: pickup/return dates, driver and licence check,
  daily/weekly pricing, included kilometres and extra-km price.
* Holds expire automatically; overlapping bookings are blocked.
* Handover checklist (exterior, habitation, interior, documents)
  generated from your configurable inventory items.
* Return checklist with mileage: extra kilometres are billed
  automatically, damage/fuel/cleaning charges added as lines.
* Security deposit tracked from receipt to release/deduction.
* Final invoice generated from base rental + extras and charges.
* Automatic reminders: pickup tomorrow, return tomorrow,
  overdue returns, expiring holds (cron).
* OWL dashboard: fleet availability, pickups/returns today,
  overdue list, maintenance deadlines, 14-day activity, revenue.
* Printable rental contract and inventory sheets (PDF).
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
        'data/camper_data.xml',
        'views/camper_views.xml',
        'views/report_camper.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'camper_rental_manager/static/src/js/camper_dashboard.js',
            'camper_rental_manager/static/src/components/camper_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_rentals.png',
        'static/description/screenshot_03_vehicle.png',
        'static/description/screenshot_04_contract.png',
        'static/description/screenshot_05_handover.png',
        'static/description/screenshot_06_return.png',
        'static/description/screenshot_07_contract_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

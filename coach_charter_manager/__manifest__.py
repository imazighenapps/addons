# -*- coding: utf-8 -*-
{
    'name': 'Coach Charter Manager Pro',
    'version': '18.0.1.0.0',
    'summary': 'Complete coach hire operations suite: fleet with rates and inspection deadlines, drivers with licence tracking, charter quotes priced per km and per hour, vehicle and driver double-booking protection, trip sheets, actual kilometre/hour invoicing, reminders and an OWL dashboard.',
    'description': '''Coach Charter Manager Pro - Coach & minibus hire with driver
=================================================================
Run a coach hire business from quote to final invoice: fleet,
driver roster, charter pricing, dispatch and trip follow-up.

* Fleet of coaches and minibuses: seats, amenities, current
  mileage, km/hour rates and insurance / inspection /
  tachograph deadlines with alerts.
* Charter quotes with pickup and drop-off, estimated kilometres
  and hours priced automatically (per-km + per-hour rates).
* Double-booking protection on both the vehicle and the driver;
  passenger capacity checked against the vehicle seats.
* Driver licence checks at confirmation (category and expiry).
* Trip sheets with the itinerary legs for the driver.
* Actual kilometres and hours recorded at trip end drive the
  final invoice, plus extras: tolls, parking, waiting time,
  driver overnight and damage charges.
* Automatic reminders: trips tomorrow and quotes waiting for
  an answer (cron).
* Printable charter quote/contract and driver trip sheet (PDF).
* OWL dashboard: trips today, fleet availability, maintenance
  and licence deadlines, monthly revenue.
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
        'data/charter_data.xml',
        'views/charter_views.xml',
        'views/report_charter.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'coach_charter_manager/static/src/js/charter_dashboard.js',
            'coach_charter_manager/static/src/components/charter_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_trips.png',
        'static/description/screenshot_03_vehicle.png',
        'static/description/screenshot_04_trip.png',
        'static/description/screenshot_05_itinerary.png',
        'static/description/screenshot_06_trip_sheet.png',
        'static/description/screenshot_07_quote_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

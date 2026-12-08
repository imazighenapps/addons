# -*- coding: utf-8 -*-
{
    'name': 'Event Venue Manager Pro',
    'version': '19.0.1.0.0',
    'summary': 'Complete reception venue suite: spaces with capacities and day/weekend rates, bookings with holds and double-booking protection, payment milestones with reminders, vendors, day sheet and contract PDFs, invoicing and an OWL dashboard.',
    'description': '''Event Venue Manager Pro - Reception venue & event space rental
==================================================================
Run an independent reception venue from the first hold to the
final invoice: spaces, bookings, payment schedules, vendors and
the event day sheet.

* Spaces with capacities per setup (banquet, theatre, cocktail,
  classroom), day and weekend rates, included furniture, photos.
* Event bookings: wedding, corporate or private party, with
  setup/event/teardown times and several spaces per event.
* Soft holds with automatic expiry; overlapping bookings on the
  same space are blocked automatically.
* Setup computed from the guest count: tables and chairs needed,
  capacity warning when the spaces are too small.
* Payment milestones (deposit, second payment, balance) generated
  at confirmation, with automatic due-date reminders.
* Vendor lineup per event: caterer, DJ, photographer, florist...
  with arrival and departure times.
* Printable rental contract and event day sheet (PDF) with the
  full timeline, setup counts, vendors and access notes.
* Post-event record: actual guests, incidents and damage charges,
  final invoice from space fees plus extras and charges.
* OWL dashboard: upcoming events, expiring holds, payments due,
  next-30-days occupancy and monthly revenue.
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
        'data/venue_data.xml',
        'views/venue_views.xml',
        'views/report_venue.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'event_venue_manager/static/src/js/venue_dashboard.js',
            'event_venue_manager/static/src/components/venue_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_bookings.png',
        'static/description/screenshot_03_space.png',
        'static/description/screenshot_04_booking.png',
        'static/description/screenshot_05_milestones.png',
        'static/description/screenshot_06_vendors.png',
        'static/description/screenshot_07_day_sheet_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

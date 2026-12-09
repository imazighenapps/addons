# -*- coding: utf-8 -*-
{
    'name': 'Concrete Pump Manager',
    'version': '18.0.1.0.0',
    'summary': 'Pompes béton louées avec opérateur : anti-chevauchement '
               'dur des bookings, ticket d\'intervention horodaté et '
               'signé, calcul tarifaire figé à la signature '
               '(minimum, arrondi, attente, km, nettoyage, suppléments), '
               'brouillon de facture unique et dashboard dispatch OWL.',
    'description': """
Concrete Pump Manager
=====================
Hire out concrete pumps with operator to construction companies —
without any concrete production: pumps, site bookings, field tickets
and transparent hourly billing.

* Per-pump catalogue and tariffs (hourly rate, minimum billable
  hours, rounding by started slice, waiting franchise, transport
  per km, cleaning outside depot, night/weekend surcharges).
* Hard anti-overlap on confirmed bookings, for the pump AND for the
  operator (semi-open intervals, locked resources, pre-create guards).
* Signed intervention ticket: timeline, pumped m3, waiting segments
  with cause, engine counters, entered signatures.  Pricing is a
  frozen snapshot at signature time.
* One idempotent draft ``out_invoice`` per signed ticket, never
  posted automatically.  No stock movement.
* Daily activity alerts: unsigned tickets at J+1, pump maintenance
  threshold reached.  OWL dispatch dashboard (current job, today and
  rolling 7-day utilisation over 168 h).

No batching plant, no mixer dispatch, no GPS, no fleet link:
the vehicle registration is free text on the pump.  Prices are per
pump only in V1.  Demo data included.
""",
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services',
    'license': 'OPL-1',
    'price': 129.0,
    'currency': 'EUR',
    'depends': ['base', 'mail', 'product', 'account', 'web'],
    # Loading order frozen by spec §6.5: sequences/crons, security,
    # report before the views, actions before the views that
    # reference them, menus last (dashboard client action first).
    'data': [
        'data/sequence.xml',
        'data/cron.xml',
        'security/res.groups.xml',
        'security/ir.model.access.csv',
        'security/ir.rule.xml',
        'report/concrete_pump_report.xml',
        # The dashboard client action lives in actions.xml
        # (spec §6.5) and is loaded here, before the menus.
        'views/actions.xml',
        'views/pump_views.xml',
        'views/booking_views.xml',
        'views/intervention_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'concrete_pump_manager/static/src/components/'
            'concrete_pump_dashboard.js',
            'concrete_pump_manager/static/src/components/'
            'concrete_pump_dashboard.xml',
            'concrete_pump_manager/static/src/components/'
            'concrete_pump_dashboard.scss',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_pumps.png',
        'static/description/screenshot_03_pump.png',
        'static/description/screenshot_04_bookings.png',
        'static/description/screenshot_05_booking.png',
        'static/description/screenshot_06_intervention.png',
        'static/description/screenshot_07_ticket_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

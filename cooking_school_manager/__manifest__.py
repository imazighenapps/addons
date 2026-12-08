# -*- coding: utf-8 -*-
{
    'name': 'Cooking School Manager Pro',
    'version': '19.0.1.0.0',
    'summary': 'Complete cooking school suite: courses, chef sessions with seat capacity and waiting lists, registrations with dietary alerts, ingredient shopping lists costed per participant, invoicing, reminders and an OWL dashboard.',
    'description': '''Cooking School Manager Pro - Cooking classes & culinary workshops
=====================================================================
Run a cooking school end to end: course programs, chef-led
sessions, registrations with waiting lists, ingredient shopping
lists and invoicing.

* Courses with level (beginner to advanced, kids, corporate),
  duration, price per person and min/max group size.
* Sessions with chef instructor, kitchen location, menu details
  and a seat capacity enforced at registration time.
* Waiting list with automatic promotion when seats free up
  (on cancellation or by daily cron).
* Registrations with dietary and allergy notes, highlighted on
  the session sheet.
* Ingredient lines per session: quantity per person expands to
  a costed shopping list for the booked seats.
* Invoicing per registration from the session price.
* Automatic reminders the day before each session (cron).
* Printable session sheet (participants, allergies, shopping
  list) and participation certificates (PDF).
* OWL dashboard: upcoming sessions, fill rates, waiting lists,
  allergy alerts and monthly revenue.
* Demo data included. Multi-company. Role-based access.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 139.0,
    'currency': 'EUR',
    'depends': ['base', 'account', 'mail', 'web'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/cooking_data.xml',
        'views/cooking_views.xml',
        'views/report_cooking.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'cooking_school_manager/static/src/js/cooking_dashboard.js',
            'cooking_school_manager/static/src/components/cooking_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_sessions.png',
        'static/description/screenshot_03_course.png',
        'static/description/screenshot_04_session.png',
        'static/description/screenshot_05_ingredients.png',
        'static/description/screenshot_06_session_sheet.png',
        'static/description/screenshot_07_certificate.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

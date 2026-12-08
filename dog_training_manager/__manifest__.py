# -*- coding: utf-8 -*-
{
    'name': 'Dog Training Manager Pro',
    'version': '19.0.1.0.0',
    'summary': 'Complete dog training school suite: dog files with vaccination and reactivity alerts, courses with skills curricula, sessions with enforced capacity and waiting lists, skill assessments, board & train stays with daily report cards, invoicing, reminders and an OWL dashboard.',
    'description': '''Dog Training Manager Pro - Dog training school & coaching
=============================================================
Run a dog training business end to end: dog files, course
programs, trainer sessions, registrations with waiting lists,
skill progress and board & train stays.

* Dog files: breed, age, owner, vaccination deadlines, vet,
  reactivity level, muzzle requirement and behavior notes.
* Courses from puppy socialization to reactivity rehab, group,
  private or board & train, with a skills curriculum per course.
* Sessions with enforced dog capacity: overbooking is blocked,
  the waiting list is promoted automatically (FIFO) when a
  place frees up, by cancellation or by daily cron.
* Skill assessments per dog (learning / mastered) building the
  dog\u2019s real progression over the program.
* Board & train stays with daily report cards: activities,
  appetite, behavior and homework for the owner.
* Vaccination, session and pickup reminders (cron).
* Invoicing per registration and per stay.
* Printable session sheets and board & train report cards (PDF).
* OWL dashboard: upcoming sessions, fill rates, dogs in stay,
  vaccination deadlines and reactivity alerts.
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
        'data/dog_data.xml',
        'views/dog_views.xml',
        'views/report_dog.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dog_training_manager/static/src/js/dog_dashboard.js',
            'dog_training_manager/static/src/components/dog_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_sessions.png',
        'static/description/screenshot_03_dog.png',
        'static/description/screenshot_04_session.png',
        'static/description/screenshot_05_stay.png',
        'static/description/screenshot_06_stay_card.png',
        'static/description/screenshot_07_session_sheet.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

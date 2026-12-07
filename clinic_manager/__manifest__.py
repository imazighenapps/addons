# -*- coding: utf-8 -*-
{
    'name': 'Clinic Manager Pro',
    'version': '19.0.1.0.0',
    'summary': 'Complete medical practice suite: patients, agenda with waiting room, consultations, prescriptions, medical certificates, exams, vaccinations, billing with insurance split, automatic reminders and an OWL dashboard.',
    'description': '''Clinic Manager Pro - Complete medical practice management
===========================================================
Run the whole practice in Odoo: patient files, appointment agenda,
waiting room, consultations, prescriptions, medical certificates,
requested exams, vaccinations, consumed stock, and billing with
insurance splitting — plus automatic appointment reminders and a
live OWL dashboard for the reception desk.

* Patient files: contacts, birth date, blood type, allergies alert,
  chronic conditions, current medications, insurance and coverage rate.
* Agenda with overlap protection, vital signs at check-in,
  teleconsultation links and a scheduled/arrived/in-consultation/
  done workflow.
* Waiting-room flow managed from the dashboard: check-in and start
  consultation without leaving the board.
* Consultations (history, examination, diagnosis, treatment),
  follow-up scheduling and medical certificates.
* Prescriptions with printable ordonnance reports.
* Requested exams (lab/imaging) with results and documents.
* Vaccination history with next-due tracking.
* Billing acts, consultation fees and patient/insurance split
  invoices generated from the consultation.
* Consumed products taken from stock on consultation.
* Automatic appointment reminders the day before (cron).
* OWL dashboard client action: today's agenda, waiting queue,
  activity and revenue indicators, refreshed automatically.
* Demo data included. Multi-company. Role-based access
  (receptionist, doctor, manager).
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 149.0,
    'currency': 'EUR',
    'depends': ['base', 'account', 'mail', 'stock', 'web'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/clinic_views.xml',
        'views/report_clinic.xml',
        'data/cron.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'clinic_manager/static/src/js/clinic_dashboard.js',
            'clinic_manager/static/src/components/clinic_dashboard.xml',
            'clinic_manager/static/src/js/clinic_waiting_room.js',
            'clinic_manager/static/src/components/clinic_waiting_room.xml',
            'clinic_manager/static/src/js/clinic_agenda.js',
            'clinic_manager/static/src/components/clinic_agenda.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_agenda.png',
        'static/description/screenshot_11_waiting_room.png',
        'static/description/screenshot_03_patient.png',
        'static/description/screenshot_04_appointment.png',
        'static/description/screenshot_06_prescription.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

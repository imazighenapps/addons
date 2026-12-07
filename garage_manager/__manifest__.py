# -*- coding: utf-8 -*-
{
    'name': 'Garage Manager Pro',
    'version': '19.0.1.0.0',
    'summary': 'Complete workshop suite: vehicles, check-in, multipoint inspection, estimate approval, repair orders, parts and labour, quality check, delivery, invoicing, reminders and an OWL dashboard.',
    'description': '''Garage Manager Pro - Complete vehicle workshop management
=========================================================
Run the whole workshop from check-in to invoice: vehicle files,
multipoint inspection, customer-approved estimates, repair orders
with parts and labour, quality check, delivery and invoicing.

* Vehicle file per plate: make, model, VIN, fuel, mileage, insurance.
* Check-in record: mileage, fuel level, keys, visible damage, photos.
* Multipoint inspection checklist, configurable per workshop.
* Estimate with labour and parts lines, taxes and validity date.
* Customer approval tracked before any work starts.
* Repair orders with technician and bay assignment, real duration.
* Quality check gate: a vehicle cannot be delivered before QC.
* Delivery record and automatic invoice generation from the lines.
* Automatic reminders: unapproved estimates and vehicles waiting.
* Workshop dashboard (OWL): live stages, 14-day activity, ready
  vehicles, pending estimates, technician load and monthly revenue.
* Printable repair order and customer estimate (PDF).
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
        'data/garage_data.xml',
        'views/garage_views.xml',
        'views/report_garage.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'garage_manager/static/src/js/garage_dashboard.js',
            'garage_manager/static/src/components/garage_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_orders.png',
        'static/description/screenshot_03_vehicle.png',
        'static/description/screenshot_04_inspection.png',
        'static/description/screenshot_05_order.png',
        'static/description/screenshot_06_estimate.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

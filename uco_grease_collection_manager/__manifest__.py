# -*- coding: utf-8 -*-
{
    'name': 'UCO Grease Collection Manager',
    'version': '18.0.1.0.0',
    'summary': 'Used cooking oil collection: contracts by the litre, container pickups, grease-trap lines, depot tanks and refiner sales.',
    'description': '''UCO Grease Collection Manager - from restaurant fryer to refiner
======================================================================
Regional collectors buy used cooking oil (UCO) by the litre at
restaurants and hotels, store it in depot tanks and resell it by the
litre to refiners. This module keeps the whole trade in one place:

* Client-site contracts: buy by the litre, billed collection service
  or mixed mode, per-litre prices, weekly / biweekly / monthly rounds
  and a filling threshold.
* Containers at the client (drum, IBC, client tank) with a unique
  label code per company and an empty/full status tracked by the
  workflow.
* Field pickups: presented / accepted litres per container, quality
  code (conforming, water/waste refusal, suspect), mandatory refusal
  or adjustment reasons, a photo attachment per line, and separate
  grease-trap lines (m3 pumped, cleaning done). The site signature is
  a name plus a date.
* Depot validation gates: no validation without a refusal reason, an
  adjustment reason, a signature or the price-override reason.
* Tank ledger: every validated pickup enters the tank, every refiner
  sale leaves it. Overselling the tank stock is blocked at sale
  confirmation and at direct movement creation.
* Drafts, never posted automatically: supplier bill (in_invoice) at
  the contract price on validated litres, or service invoice
  (out_invoice), created at validation and idempotent; the refiner
  sale creates its own draft invoice on demand.
* Monthly customer statement wizard and PDF reports (pickup slip and
  monthly statement), neutral documents with no national form.
* Daily crons: generate planned pickups, alert containers full for
  over 48 hours, alert contracts expiring within 30 days.
* OWL dashboard: litres of the month and delta, today's rounds,
  containers full over 48 h, contamination refusals, total tank
  stock, margin per litre and contracts expiring soon.
* Demo data included. Multi-company isolation, role-based access:
  collectors enter pickups, managers validate and sell.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Operations/Operations',
    'license': 'OPL-1',
    'price': 119.0,
    'currency': 'EUR',
    'depends': [
        'base',
        'mail',
        'product',
        'account',
        'web',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'report/uco_pickup_report.xml',
        'report/uco_monthly_statement_report.xml',
        'views/uco_actions.xml',
        'views/uco_views.xml',
        'views/uco_dashboard.xml',
        'views/uco_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'uco_grease_collection_manager/static/src/js/uco_dashboard.js',
            'uco_grease_collection_manager/static/src/components/uco_dashboard.xml',
        ],
    },
    'demo': [
        'demo/demo.xml',
    ],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_contracts.png',
        'static/description/screenshot_03_contract.png',
        'static/description/screenshot_04_pickups.png',
        'static/description/screenshot_05_pickup.png',
        'static/description/screenshot_06_pickup_pdf.png',
        'static/description/screenshot_07_statement_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

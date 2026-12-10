# -*- coding: utf-8 -*-
{
    'name': 'Motorhome Dealer Manager',
    'version': '19.0.1.0.0',
    'summary': 'After-sales suite for motorhome/caravan dealers: serialized units, multi-zone workshop orders with checklists, annual service campaigns, winterization and monthly storage billing, warranty claims, OWL dashboard and 3 PDF documents.',
    'description': '''
Motorhome Dealer Manager - after-sales for motorhome & caravan dealers
=========================================================================
Run the recurring service business of a motorhome dealership:

* Serialized unit register: habitation serial number, VIN, brand/model,
  owner, sale date, configurable engine/habitation service intervals.
* Multi-zone workshop: repair orders split by engine / habitation /
  accessories zones, one zone per type, with configurable checklists,
  quote acceptance gate and completion gate per open zone.
* Annual service campaigns: units due within the company lead time
  (delays included) raise a follow-up activity exactly once per due
  combination; completing an annual service reschedules the next due
  dates and produces the annual service attestation (PDF).
* Winterization & storage: monthly storage contracts on single-capacity
  yard locations, winterization/recommissioning task lists, and one
  draft (never posted) storage invoice per contract and month.
* Warranty claims linked to units and repair orders.
* OWL dashboard, printable repair order, annual attestation and
  storage voucher (winterization / recommissioning).

Parts lines are tracked for information only in V1 (no stock moves).
All amounts are excl. tax; taxes are completed by accounting before
posting. Multi-company, role-based access, demo data included.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services',
    'license': 'OPL-1',
    'price': 129.0,
    'currency': 'EUR',
    'depends': ['base', 'mail', 'product', 'account', 'web'],
    'data': [
        'security/motorhome_security.xml',
        'security/ir.model.access.csv',
        'data/motorhome_sequences.xml',
        'data/motorhome_crons.xml',
        'report/motorhome_reports.xml',
        'report/motorhome_repair_order_templates.xml',
        'report/motorhome_annual_attestation_templates.xml',
        'report/motorhome_storage_voucher_templates.xml',
        'views/motorhome_dashboard_action.xml',
        'views/motorhome_yard_location_views.xml',
        'views/motorhome_unit_views.xml',
        'views/motorhome_checklist_views.xml',
        'views/motorhome_repair_order_views.xml',
        'views/motorhome_storage_contract_views.xml',
        'views/motorhome_warranty_claim_views.xml',
        'views/res_company_views.xml',
        'views/motorhome_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'motorhome_dealer_manager/static/src/dashboard/motorhome_dashboard.js',
            'motorhome_dealer_manager/static/src/dashboard/motorhome_dashboard.xml',
        ],
    },
    'demo': ['demo/demo.xml'],
    'images': [
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_units.png',
        'static/description/screenshot_03_unit.png',
        'static/description/screenshot_04_repair_orders.png',
        'static/description/screenshot_05_repair_order.png',
        'static/description/screenshot_06_repair_order_pdf.png',
        'static/description/screenshot_07_annual_attestation_pdf.png',
        'static/description/screenshot_08_storage_contract.png',
        'static/description/screenshot_09_storage_voucher_pdf.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

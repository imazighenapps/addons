# -*- coding: utf-8 -*-
{
    'name': 'PrintFleet Manager',
    'version': '18.0.1.0.0',
    'summary': 'Monthly meter readings, anomaly checks and one-click click-based '
               'invoicing with monthly minimum for copier and printer dealers.',
    'description': '''
PrintFleet Manager - Meter Readings In, Click Invoices Out
==========================================================
Meter readings arrive by phone, spreadsheet or e-mail, get retyped without
any control, and nobody notices the decreasing index or the forgotten
machine until the customer disputes the bill. The monthly minimum is not
applied, thousands of clicks leak away, and invoicing month-end becomes a
chase instead of a click.

PrintFleet Manager keeps the whole chain in Odoo, from the counter reading
to the draft invoice:

* Customer sites and machines tracked by serial number, with current
  counters always reflecting the latest reading.
* Click contracts per machine: B&W and colour click prices, monthly HT
  minimum per machine, contract states and expiry alerts.
* Controlled monthly readings: pages computed against the previous
  reading (or the installation index for the first one), decreasing
  indexes refused, abnormal jumps flagged, one reading per machine and
  per month.
* One-click invoicing: a draft customer invoice per site and period with
  B&W, colour and minimum-adjustment lines, price snapshots on the
  readings, and a strict no-invoice-until-complete rule.
* Scheduled reminders for missing readings, relaunch mails, automatic
  previous-period invoicing on the 1st, contract expiry alerts, service
  visits with parts, PDF reports and a live dashboard.

No network polling: readings are entered monthly by your back office or
your technicians. Multi-company supported, Community and Enterprise,
no external dependency.
''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Services/Project',
    'license': 'OPL-1',
    'price': 129.0,
    'currency': 'EUR',
    'depends': [
        'base',
        'account',
        'mail',
        'web',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_company.xml',
        'data/sequence.xml',
        'data/product.xml',
        'data/cron.xml',
        'report/print_meter_report.xml',
        'report/print_visit_report.xml',
        'views/print_fleet_views.xml',
        'views/print_fleet_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'print_fleet_manager/static/src/js/print_dashboard.js',
            'print_fleet_manager/static/src/xml/print_dashboard.xml',
        ],
    },
    'demo': [
        'demo/demo.xml',
    ],
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/screenshot_01_dashboard.png',
        'static/description/screenshot_02_devices.png',
        'static/description/screenshot_03_device.png',
        'static/description/screenshot_04_contract.png',
        'static/description/screenshot_05_readings.png',
        'static/description/screenshot_06_meter_report.png',
        'static/description/screenshot_07_visit_report.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}

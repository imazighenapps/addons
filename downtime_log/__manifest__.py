# -*- coding: utf-8 -*-
{
    'name': 'Downtime',
    'version': '18.0.2.0.0',
    'summary': 'Track production downtime, causes, losses, and availability with explainable workflows and loss intelligence reports.',
    'description': '''Downtime & Loss Intelligence
=================================
Unplanned stops are often discussed from memory, which makes it hard to
know how much time a machine really lost and which reasons repeat most.
Without a consistent log, availability, MTBF and MTTR remain estimates
instead of measurable indicators.

Downtime provides an Odoo register for each machine and every stop event
linked to it. You record the stop reason, start time and end time, and
the module computes the stop duration for each event. Machine counters
then aggregate the number of stops, total downtime and average repair
time so teams can review performance with facts. The result is a simple
timeline that turns scattered interruptions into actionable metrics.

* A machine register with planned operating time for analysis.
* Stop records with reason, start, end and computed duration.
* Running and closed stop states with a one-click close action.
* Stored counters for stop count and total downtime per machine.
* Computed MTTR and availability indicators per machine.
* Search filters and groupings by machine, state and reason.
* Multi-company isolation for separate plants or workshops.''',
    'author': 'Farid SLIMANI',
    'website': 'https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI',
    'support': 'imazighenapps@gmail.com',
    'category': 'Operations/Operations',
    'license': 'OPL-1',
    'price': 79.0,
    'currency': 'EUR',
    'depends': [
        'base',
        'mail',
        'mrp',
        'maintenance',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/sequence.xml',
        'views/downtime_category_views.xml',
        'views/downtime_cause_views.xml',
        'views/downtime_loss_rule_views.xml',
        'views/downtime_machine_0_views.xml',
        'views/downtime_event_1_views.xml',
        'views/menus.xml',
    ],
    'images': [
        'static/description/banner.png',
        'static/description/screenshot_01_events.png',
        'static/description/screenshot_02_event_form.png',
        'static/description/screenshot_03_machines.png',
        'static/description/screenshot_04_causes_categories.png',
        'static/description/screenshot_05_loss_analysis.png',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}

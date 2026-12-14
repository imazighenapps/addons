# -*- coding: utf-8 -*-
{
    "name": "Machine Fleet and Downtime Management",
    "version": "19.0.1.0.0",
    "category": "Maintenance",
    "summary": "Manage machine fleet, criticality and downtime events with duration tracking.",
    "description": "Register machines with criticality and MTBF targets.\nLog downtime events and compute duration automatically.\nAnalyze causes and production impact.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/maintenance_gestion_parc_machine_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

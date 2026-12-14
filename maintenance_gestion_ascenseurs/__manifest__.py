# -*- coding: utf-8 -*-
{
    "name": "Lift Fleet and Periodic Inspection",
    "version": "19.0.1.0.0",
    "category": "Maintenance",
    "summary": "Lift units, statutory inspections, five-year examinations, breakdowns and out-of-service periods",
    "description": "Manage every lift as a unit: drive type, rated load, rated speed and installation date.\nSchedule statutory annual inspections and five-year thorough examinations with the approved inspection body.\nRecord breakdowns, passenger entrapments and out-of-service periods with real downtime in hours.\nCompute the maximum passenger load and block inconsistent inspection dates.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/maintenance_gestion_ascenseurs_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

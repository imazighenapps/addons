# -*- coding: utf-8 -*-
{
    "name": "Loading Dock Scheduling Management",
    "version": "19.0.1.0.0",
    "category": "Logistics",
    "summary": "Schedule loading dock bookings, carriers and turnaround windows.",
    "description": "Register loading docks and equipment.\nPlan dock bookings with carriers and time windows.\nControl end time after start time and track pallet volumes.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/logistique_gestion_quais_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

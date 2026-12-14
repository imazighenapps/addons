# -*- coding: utf-8 -*-
{
    "name": "Cross-Docking Operation Management",
    "version": "19.0.1.0.0",
    "category": "Logistics",
    "summary": "Plan cross-docking operations, dock assignments and turnaround times.",
    "description": "Register docks with capacity and direction.\nPlan cross-dock operations linking inbound and outbound flows.\nTrack pallet counts and turnaround duration.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/logistique_gestion_cross_docking_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

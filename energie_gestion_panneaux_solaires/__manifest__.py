# -*- coding: utf-8 -*-
{
    "name": "Solar Plant Production and Maintenance Management",
    "version": "19.0.1.0.0",
    "category": "Energy",
    "summary": "Monitor solar plants, production readings, performance ratio and panel cleaning operations.",
    "description": "Register solar plants with installed capacity and expected production.\nTrack production readings and compute performance ratio from irradiation.\nPlan and record panel cleaning to limit soiling losses.\nKeep a maintenance history per plant.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/energie_gestion_panneaux_solaires_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

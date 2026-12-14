# -*- coding: utf-8 -*-
{
    "name": "Water Consumption Monitoring Management",
    "version": "19.0.1.0.0",
    "category": "Environment",
    "summary": "Monitor water meters, consumption readings, leaks and saving actions.",
    "description": "Register water meters by usage type.\nTrack readings, consumption, cost and leak suspicion.\nPlan water-saving actions and measure actual savings.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 49,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/environnement_gestion_consommation_d_eau_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

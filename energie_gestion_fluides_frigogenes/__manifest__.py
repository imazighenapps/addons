# -*- coding: utf-8 -*-
{
    "name": "Refrigerant Gas and F-Gas Compliance Management",
    "version": "19.0.1.0.0",
    "category": "Energy",
    "summary": "Track refrigerant equipment, leak checks, charges and CO2 equivalent for F-Gas compliance.",
    "description": "Manage refrigerant-containing equipment and their nominal charges.\nRecord leak detections, repairs and recovered quantities with net loss calculation.\nPlan leak tests and interventions to meet F-Gas regulatory obligations.\nCompute CO2 equivalent (tCO2e) from GWP and refrigerant charge.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/energie_gestion_fluides_frigogenes_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

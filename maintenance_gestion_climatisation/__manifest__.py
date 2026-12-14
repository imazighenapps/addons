# -*- coding: utf-8 -*-
{
    "name": "Air Conditioning Units and Refrigerant Management",
    "version": "19.0.1.0.0",
    "category": "Maintenance",
    "summary": "AC units, refrigerant charges, F-Gas leak tests and seasonal maintenance plans",
    "description": "Register every air conditioning unit with its type, cooling capacity and refrigerant charge.\nCompute the CO2 equivalent of each charge and derive the mandatory F-Gas leak test frequency.\nRecord leak tests performed by certified technicians, refrigerant top-ups and detected leak rates.\nPlan seasonal start-up, peak-load and winter shutdown tasks per unit.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/maintenance_gestion_climatisation_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

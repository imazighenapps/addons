# -*- coding: utf-8 -*-
{
    "name": "Product Carbon Footprint Management",
    "version": "18.0.1.0.0",
    "category": "Environment",
    "summary": "Compute product carbon footprint by lifecycle stage and emission factors.",
    "description": "Define products and functional units for carbon footprint assessment.\nCapture lifecycle emission lines with quantities and emission factors.\nCompute total CO2e automatically per product.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/environnement_gestion_empreinte_carbone_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

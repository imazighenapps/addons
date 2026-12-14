# -*- coding: utf-8 -*-
{
    "name": "Cold Chain Temperature Management",
    "version": "18.0.1.0.0",
    "category": "Logistics",
    "summary": "Monitor cold enclosures, temperature readings and excursion alerts.",
    "description": "Register cold rooms, freezers and refrigerated vehicles with target ranges.\nRecord temperature readings and automatically detect excursions.\nDocument corrective actions for HACCP compliance.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/logistique_gestion_chaine_du_froid_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

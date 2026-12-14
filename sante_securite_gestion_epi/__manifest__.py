# -*- coding: utf-8 -*-
{
    "name": "Personal Protective Equipment Management",
    "version": "19.0.1.0.0",
    "category": "Health & Safety",
    "summary": "Manage PPE stock, issuance, expiry and reorder needs.",
    "description": "Register PPE items by category and standard.\nTrack issuance to employees with size and expiry date.\nCompute reorder needs and expired equipment automatically.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/sante_securite_gestion_epi_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

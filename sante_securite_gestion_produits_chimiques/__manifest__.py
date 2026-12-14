# -*- coding: utf-8 -*-
{
    "name": "Chemical Product and Exposure Management",
    "version": "19.0.1.0.0",
    "category": "Health & Safety",
    "summary": "Manage chemical inventory, SDS, storage and workstation exposure assessments.",
    "description": "Register chemical products with hazard class and SDS status.\nTrack storage locations and quantities.\nAssess exposure by workstation and define required PPE.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/sante_securite_gestion_produits_chimiques_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

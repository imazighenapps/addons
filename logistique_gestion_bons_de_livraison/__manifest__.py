# -*- coding: utf-8 -*-
{
    "name": "Delivery Note and Proof of Delivery Management",
    "version": "18.0.1.0.0",
    "category": "Logistics",
    "summary": "Manage delivery notes, lines, received quantities and delivery discrepancies.",
    "description": "Create delivery notes with carrier and destination details.\nTrack expected versus received quantities per line and compute gaps.\nFlag discrepancies for dispute handling.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 49,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/logistique_gestion_bons_de_livraison_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

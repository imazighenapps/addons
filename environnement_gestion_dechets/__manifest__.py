# -*- coding: utf-8 -*-
{
    "name": "Waste Stream and Pickup Management",
    "version": "19.0.1.0.0",
    "category": "Environment",
    "summary": "Manage waste streams, pickups, manifests and recovery indicators.",
    "description": "Register waste streams with EWC codes and storage limits.\nTrack pickups, treatment destinations and manifest numbers.\nCompute recovery rate indicators per period and site.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/environnement_gestion_dechets_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

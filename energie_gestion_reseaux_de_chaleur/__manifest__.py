# -*- coding: utf-8 -*-
{
    "name": "District Heating Network Management",
    "version": "19.0.1.0.0",
    "category": "Energy",
    "summary": "Manage heat substations, delivered energy readings, network losses and incidents.",
    "description": "Register heat substations with contract power and temperature settings.\nTrack delivered and billed energy and compute network losses.\nLog incidents such as leaks, pressure drops and outages.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/energie_gestion_reseaux_de_chaleur_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

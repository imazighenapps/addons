# -*- coding: utf-8 -*-
{
    "name": "Carrier and Shipment Performance Management",
    "version": "19.0.1.0.0",
    "category": "Logistics",
    "summary": "Manage carriers, shipments, on-time delivery and transport incidents.",
    "description": "Register carriers, transport modes and service targets.\nTrack shipments and compute on-time delivery automatically.\nRecord incidents and transport costs.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 49,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/logistique_gestion_transporteurs_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

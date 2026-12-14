# -*- coding: utf-8 -*-
{
    "name": "Warehouse Location Management",
    "version": "19.0.1.0.0",
    "category": "Logistics",
    "summary": "Manage warehouse locations, capacity and occupancy rates.",
    "description": "Structure warehouse locations by zone, aisle, rack and level.\nTrack pallet capacity and current occupancy.\nCompute occupancy rate and flag full locations.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 49,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/logistique_gestion_emplacement_entrepot_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

# -*- coding: utf-8 -*-
{
    "name": "Spare Parts Inventory Management",
    "version": "18.0.1.0.0",
    "category": "Maintenance",
    "summary": "Manage spare parts stock, reorder thresholds and stock movements.",
    "description": "Register spare parts with minimum stock and lead time.\nCompute reorder need automatically from stock versus minimum.\nTrack receipts, issues and adjustments.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 49,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/maintenance_gestion_pieces_de_rechange_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

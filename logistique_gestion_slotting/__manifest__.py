# -*- coding: utf-8 -*-
{
    "name": "Warehouse Slotting Management",
    "version": "18.0.1.0.0",
    "category": "Logistics",
    "summary": "Classify items by rotation and plan slotting relocations.",
    "description": "Classify SKUs by ABC rotation and picking frequency.\nRecommend locations and plan relocation tasks.\nTrack slotting reasons and completion.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/logistique_gestion_slotting_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

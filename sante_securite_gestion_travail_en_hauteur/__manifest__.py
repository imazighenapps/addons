# -*- coding: utf-8 -*-
{
    "name": "Work at Height Permit Management",
    "version": "19.0.1.0.0",
    "category": "Health & Safety",
    "summary": "Manage work-at-height sites, permits and safety checks.",
    "description": "Register work-at-height sites and access types.\nIssue permits with harness, anchor and weather checks.\nTrack supervisor authorization and closure.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/sante_securite_gestion_travail_en_hauteur_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

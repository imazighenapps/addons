# -*- coding: utf-8 -*-
{
    "name": "Confined Space Entry Permit Management",
    "version": "18.0.1.0.0",
    "category": "Health & Safety",
    "summary": "Manage confined spaces, entry permits and atmosphere safety checks.",
    "description": "Register confined spaces and rescue plans.\nIssue entry permits with supervisor and attendant.\nCheck atmosphere safety (O2, LEL, H2S, CO) automatically.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/sante_securite_gestion_espace_confine_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

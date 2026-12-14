# -*- coding: utf-8 -*-
{
    "name": "Electrical Safety and Permit Management",
    "version": "19.0.1.0.0",
    "category": "Health & Safety",
    "summary": "Manage electrical installations, verifications and work permits with authorizations.",
    "description": "Register electrical installations and verification dates.\nIssue electrical work permits with authorization levels (B0-H2).\nTrack lockout/tagout and supervision.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/sante_securite_gestion_electrique_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

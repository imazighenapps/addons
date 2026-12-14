# -*- coding: utf-8 -*-
{
    "name": "Risk Assessment Document Management",
    "version": "18.0.1.0.0",
    "category": "Health & Safety",
    "summary": "Manage work units, risk ratings and prevention plans for the DUER.",
    "description": "Structure work units and assess occupational risks.\nCompute risk score from severity, frequency and control level.\nTrack existing and planned prevention measures and review dates.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/sante_securite_gestion_document_unique_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

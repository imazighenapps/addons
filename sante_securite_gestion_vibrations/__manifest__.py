# -*- coding: utf-8 -*-
{
    "name": "Vibration Exposure Management",
    "version": "18.0.1.0.0",
    "category": "Health & Safety",
    "summary": "Assess hand-arm and whole-body vibration exposure against regulatory thresholds.",
    "description": "Register vibrating tools and machines with manufacturer values.\nRecord daily exposure and A(8) values.\nAutomatically classify exposure against HAV/WBV action and limit values.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/sante_securite_gestion_vibrations_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

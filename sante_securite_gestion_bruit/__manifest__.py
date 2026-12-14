# -*- coding: utf-8 -*-
{
    "name": "Workplace Noise Exposure Management",
    "version": "18.0.1.0.0",
    "category": "Health & Safety",
    "summary": "Measure workplace noise exposure and flag regulatory action levels.",
    "description": "Register noise zones and workstations.\nRecord LEX,8h and peak measurements.\nAutomatically classify action levels (80/85/87 dB) and PPE requirement.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/sante_securite_gestion_bruit_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

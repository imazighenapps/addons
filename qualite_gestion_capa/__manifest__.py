# -*- coding: utf-8 -*-
{
    "name": "CAPA Management",
    "version": "19.0.1.0.0",
    "category": "Quality",
    "summary": "Corrective and preventive actions with root cause analysis, owners, deadlines and effectiveness checks",
    "description": "Log a corrective or preventive action request from any quality event: audit, complaint, non-conformity or risk review.\nClassify the root cause with the 5M model and document the Ishikawa or 5 Why analysis.\nSplit the response into actionable steps with owners, planned dates and progress.\nVerify effectiveness with a scored before/after check and detect recurrence.\nClose the CAPA only once the effectiveness result is recorded.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/qualite_gestion_capa_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

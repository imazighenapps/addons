# -*- coding: utf-8 -*-
{
    "name": "Supplier Audits Management",
    "version": "19.0.1.0.0",
    "category": "Quality",
    "summary": "Plan, score and close supplier audits with findings, action plans and homologation status",
    "description": "Run initial, periodic and for-cause audits on your suppliers.\nScore each audit on a 100-point grid and derive the audit grade and the homologation decision.\nLog critical, major and minor findings with clause references, owners and due dates.\nTrack certification expiry and audit cycles directly on the supplier record.\nFeed the audit result back into the supplier approval status.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/qualite_gestion_audits_fournisseurs_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

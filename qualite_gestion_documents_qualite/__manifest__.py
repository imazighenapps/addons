# -*- coding: utf-8 -*-
{
    "name": "Quality Documents Management",
    "version": "18.0.1.0.0",
    "category": "Quality",
    "summary": "Control quality documents, revisions, approvals, distribution copies and periodic reviews",
    "description": "Register every quality document with its code, type and process area.\nManage versions with author, approver, approval date and change summary.\nKeep a single current version and supersede the previous one on approval.\nDistribute controlled copies to employees, departments, suppliers or certification bodies.\nSchedule periodic reviews and track acknowledgements of distributed copies.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/qualite_gestion_documents_qualite_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

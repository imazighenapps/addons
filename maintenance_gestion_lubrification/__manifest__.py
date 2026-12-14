# -*- coding: utf-8 -*-
{
    "name": "Lubrication Plan Management",
    "version": "19.0.1.0.0",
    "category": "Maintenance",
    "summary": "Manage lubrication points, schedules and application logs.",
    "description": "Define lubrication points, lubricants, quantities and frequencies.\nCompute next lubrication date automatically.\nRecord lubrication logs and observations.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 49,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/maintenance_gestion_lubrification_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

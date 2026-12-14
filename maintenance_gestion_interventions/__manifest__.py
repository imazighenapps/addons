# -*- coding: utf-8 -*-
{
    "name": "Maintenance Intervention Management",
    "version": "19.0.1.0.0",
    "category": "Maintenance",
    "summary": "Track maintenance requests, work orders, technician time and costs.",
    "description": "Register maintenance requests with priority and type.\nPlan and execute interventions with technician assignment.\nTrack duration, cost and resolution notes.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 49,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/maintenance_gestion_interventions_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

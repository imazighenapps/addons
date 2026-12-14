# -*- coding: utf-8 -*-
{
    "name": "Predictive Maintenance Monitoring",
    "version": "18.0.1.0.0",
    "category": "Maintenance",
    "summary": "Monitor sensor readings, warning thresholds and critical alerts on assets.",
    "description": "Register monitored assets with warning and critical thresholds.\nCapture sensor readings and compute status automatically.\nSupport vibration, temperature, current and pressure monitoring.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/maintenance_gestion_maintenance_predictives_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

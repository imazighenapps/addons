# -*- coding: utf-8 -*-
{
    "name": "Measuring Instrument Calibration Control",
    "version": "19.0.1.0.0",
    "category": "Maintenance",
    "summary": "Instruments, measurement ranges, calibration certificates, expanded uncertainty and drift tracking",
    "description": "Keep a register of measuring instruments with their range, resolution and maximum permissible error.\nPlan periodic calibration from a per-instrument interval expressed in months.\nRecord certificates issued by internal or external laboratories, with expanded uncertainty and observed deviation.\nCheck conformity against the tolerance and track drift as a percentage of the permissible error.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/maintenance_gestion_etalonnage_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

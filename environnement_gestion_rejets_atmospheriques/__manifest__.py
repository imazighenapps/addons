# -*- coding: utf-8 -*-
{
    "name": "Atmospheric Emissions Monitoring Management",
    "version": "19.0.1.0.0",
    "category": "Environment",
    "summary": "Monitor emission stacks, pollutant measurements and regulatory exceedances.",
    "description": "Register emission stacks and permit references.\nRecord pollutant measurements against regulatory limits.\nAutomatically flag exceedances for NOx, SO2, VOC, PM and CO.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/environnement_gestion_rejets_atmospheriques_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

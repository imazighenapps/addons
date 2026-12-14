# -*- coding: utf-8 -*-
{
    "name": "Quality Controls Management",
    "version": "18.0.1.0.0",
    "category": "Quality",
    "summary": "Control plans, measured characteristics with tolerances, control results and automatic verdicts",
    "description": "Define a control plan per item and control stage with sampling frequency and AQL level.\nList each measured characteristic with nominal value, lower and upper tolerances and unit.\nRecord control results per lot and get the in-tolerance verdict computed instantly.\nDetect out-of-tolerance results and force the action taken to be documented.\nFlag critical characteristics and the measuring device used for each check.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/qualite_gestion_controles_qualite_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

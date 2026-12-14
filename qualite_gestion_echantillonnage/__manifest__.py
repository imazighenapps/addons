# -*- coding: utf-8 -*-
{
    "name": "Sampling Management",
    "version": "19.0.1.0.0",
    "category": "Quality",
    "summary": "AQL sampling plans, received lots, withdrawals and accept or reject decisions per lot",
    "description": "Build sampling plans per standard with inspection level, AQL and acceptance and rejection numbers.\nRegister received lots with quantity, planned sample size and inspection severity.\nRecord each sample withdrawal with sampler, location and container reference.\nCompare defectives found against the acceptance number to decide accept or reject.\nControl that sample size, defectives and quantities stay consistent.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/qualite_gestion_echantillonnage_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

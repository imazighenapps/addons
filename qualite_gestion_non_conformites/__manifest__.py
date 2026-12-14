# -*- coding: utf-8 -*-
{
    "name": "Non-Conformities Management",
    "version": "19.0.1.0.0",
    "category": "Quality",
    "summary": "Detect, treat and close non-conformities with affected quantities, dispositions and cost of poor quality",
    "description": "Record every non-conformity at its detection point with the affected item and lot.\nGrade severity, quantify affected units and choose the disposition: rework, scrap, concession or return.\nCarry the cost of poor quality at detection and per treatment.\nDocument containment and rework steps with the quantity treated and the unit cost.\nClose with an effectiveness verification and a residual risk level.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/qualite_gestion_non_conformites_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

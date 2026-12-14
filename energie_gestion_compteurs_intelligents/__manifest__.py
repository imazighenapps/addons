# -*- coding: utf-8 -*-
{
    "name": "Smart Meter Reading and Consumption Control",
    "version": "18.0.1.0.0",
    "category": "Energy",
    "summary": "Communicating meters, index readings and consumption alerts with drift detection",
    "description": "Keep a reliable register of every communicating meter on your sites.\nStore meter technology, communication link and reading frequency in one place.\nCapture index readings with quality status and detect impossible index regressions.\nCompare consumption against the expected baseline and raise overconsumption alerts.\nFollow signal quality and communication losses before they create billing gaps.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/energie_gestion_compteurs_intelligents_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

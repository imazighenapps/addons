# -*- coding: utf-8 -*-
{
    "name": "Compressed Air Network and Leak Management",
    "version": "19.0.1.0.0",
    "category": "Energy",
    "summary": "Compressors, usage points and leak surveys with energy, CO2 and cost valuation",
    "description": "Compressed air is one of the most expensive utilities in a plant and usually the least measured.\nRegister each compressor with rated power, free air delivery and manufacturer pressure limits.\nTrack every air usage point with its duty cycle, required flow and detected leaks.\nRun leak surveys and value the wasted energy in kWh, CO2 and money, with a repair payback.\nFollow specific power per compressor to detect efficiency drift before it reaches the invoice.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/energie_gestion_air_comprime_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

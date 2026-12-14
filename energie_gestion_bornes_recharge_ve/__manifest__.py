# -*- coding: utf-8 -*-
{
    "name": "EV Charging Station Operations",
    "version": "19.0.1.0.0",
    "category": "Energy",
    "summary": "Charging stations, connectors and sessions with power, energy and revenue tracking",
    "description": "Operate a fleet of electric vehicle charging stations without a spreadsheet.\nDescribe each station and its connectors with power, supply type and OCPP capability.\nRecord every charging session with start, end, metered energy and peak power.\nBill sessions from a per kWh price and follow connector availability and faults.\nSpot underused chargers and recurring incidents before drivers complain.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/energie_gestion_bornes_recharge_ve_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

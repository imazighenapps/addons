# -*- coding: utf-8 -*-
{
    "name": "Customer Complaints Management",
    "version": "19.0.1.0.0",
    "category": "Quality",
    "summary": "Log customer complaints with contractual response deadlines, recovery actions and satisfaction scoring",
    "description": "Register a complaint per customer with item, lot, category and severity.\nSet the contractual response date and measure the actual response time in days.\nTrack recovery actions: acknowledgement, containment, replacement, credit note or field action.\nRecord the customer satisfaction survey after resolution with three ratings.\nFlag negative feedback and escalations to management.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/qualite_gestion_reclamations_clients_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

# -*- coding: utf-8 -*-
{
    "name": "HVAC Unit and Circuit Management",
    "version": "19.0.1.0.0",
    "category": "Energy",
    "summary": "HVAC units, hydraulic circuits and maintenance with setpoints, fluids and efficiency",
    "description": "Manage heating, ventilation and air conditioning assets as a technical fleet.\nRecord each unit with capacity, refrigerant charge and comfort setpoints.\nFollow hydraulic circuits with flow, supply and return temperatures and thermal power.\nTrack preventive and corrective interventions against each unit.\nDetect abnormal temperature gaps and refrigerant top-ups that reveal a leak.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 79,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/energie_gestion_cvc_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

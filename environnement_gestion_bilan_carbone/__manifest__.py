# -*- coding: utf-8 -*-
{
    "name": "Carbon Balance Management",
    "version": "18.0.1.0.0",
    "category": "Environment",
    "summary": "Regulatory GHG inventory per scope, versioned emission factors, tCO2e consolidation and reduction plan follow-up",
    "description": "Build the annual regulatory carbon balance of a site, a plant or a group, scope by scope.\nAttach activity data to a versioned emission factor and let the module compute tonnes of CO2 equivalent.\nRecord the data quality and the declared uncertainty of every emission post, as GHG reporting schemes require.\nConsolidate the validated posts and steer the reduction plan with expected savings, budget and payback.\nBuilt for environment managers who must deliver an auditable carbon report every year.",
    "author": "FARID SLIMANI",
    "support": "imazighenapps@gmail.com",
    "license": "OPL-1",
    "currency": "EUR",
    "price": 99,
    "depends": ["base", "mail"],
    "data": ["data/sequence.xml", "security/ir.model.access.csv", "security/security.xml", "views/environnement_gestion_bilan_carbone_views.xml"],
    "demo": ["demo/demo.xml"],
    "installable": True,
    "application": True,
    "images": ["static/description/banner.png"],
}

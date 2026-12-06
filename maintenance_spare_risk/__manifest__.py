# -*- coding: utf-8 -*-
{
    "name": "Maintenance Spare Parts Risk Manager",
    "version": "18.0.1.0.0",
    "summary": "Identify critical spare parts, quantify stockout risk, and drive explainable replenishment recommendations without automatic purchasing.",
    "description": """Maintenance Spare Parts Risk Manager
====================================

Anticipate spare-part stockouts before they stop production.

This module helps maintenance, inventory, and purchasing teams manage the
risk around critical spare parts. It links spare parts to equipment,
computes an explainable risk score from availability, lead time,
criticality, and supplier alternatives, and produces recommendations that
users can review before creating standard Odoo replenishment actions.

Key features
------------
* Criticality profiles for spare parts by company, warehouse, and equipment context.
* Equipment/spare-part links with minimum quantity, preferred supplier, and replacement notes.
* Explainable risk snapshots: availability, lead time, criticality, alternatives, and score breakdown.
* Configurable thresholds and safety targets with versioned history.
* Recommendations: replenish, transfer, repair, or review alternative supplier — never automatic PO creation.
* Vendor alternatives with lead time, price, and active status.
* Kanban, list, form, pivot, graph, and search views for risk monitoring.
* Multi-company and warehouse-aware access rules.
* Chatter tracking and auditable snapshot history.

Designed for Odoo 20 Community. Enterprise compatible when standard
Maintenance, Inventory, and Purchase apps are available.
""",
    "author": "Farid SLIMANI",
    "website": "https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI",
    "support": "imazighenapps@gmail.com",
    "category": "Inventory/Maintenance",
    "license": "OPL-1",
    "price": 129.0,
    "currency": "EUR",
    "depends": [
        "base",
        "mail",
        "maintenance",
        "stock",
        "purchase",
    ],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/sequence.xml",
        "data/cron.xml",
        "views/spare_profile_views.xml",
        "views/spare_equipment_link_views.xml",
        "views/spare_risk_snapshot_views.xml",
        "views/spare_recommendation_views.xml",
        "views/spare_vendor_option_views.xml",
        "views/menus.xml",
    ],
    "demo": [
        "demo/demo.xml",
    ],
    "images": [
        "static/description/banner.png",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}

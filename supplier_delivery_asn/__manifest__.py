# -*- coding: utf-8 -*-
{
    "name": "Supplier Delivery Performance & ASN",
    "version": "19.0.2.0.0",
    "summary": "Track supplier advance shipping notices, reconcile receipts, and measure delivery performance with explainable OTIF KPIs.",
    "description": """Supplier Delivery Performance & ASN
===================================

Make supplier deliveries predictable, visible and measurable.

Key features
------------
* ASN records linked to purchase orders and lines.
* Expected quantities, shipment/ETA, carrier and tracking.
* Reconciliation against validated Odoo receipts (no stock impact from ASN).
* Partial receipts and multi-picking support.
* Deviation detection: late/early, shortage/overage, missing reference.
* Delivery issues with owner, deadline and resolution.
* OTIF/completeness/on-time metrics by supplier and period.
* Multi-company and warehouse-aware access.

This module does not create stock moves. It is a visibility and performance layer on top of Purchase and Inventory.
""",
    "author": "Farid SLIMANI",
    "website": "https://apps.odoo.com/apps/modules/browse?author=Farid%20SLIMANI",
    "support": "imazighenapps@gmail.com",
    "category": "Inventory/Purchase",
    "license": "OPL-1",
    "price": 149.0,
    "currency": "EUR",
    "depends": ["base", "mail", "purchase", "stock"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "security/ir_rule_company.xml",
        "data/sequence.xml",
        "views/supplier_asn_views.xml",
        "views/supplier_asn_line_views.xml",
        "views/supplier_delivery_issue_views.xml",
        "views/supplier_delivery_scorecard_views.xml",
        "wizard/supplier_asn_import_wizard_views.xml",
        "views/menus.xml",
    ],
    "images": [
        "static/description/banner.png",
        "static/description/screenshot_01_asn_list.png",
        "static/description/screenshot_02_asn_form.png",
        "static/description/screenshot_03_scorecards.png",
        "static/description/screenshot_04_import_wizard.png",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}

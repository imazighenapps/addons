# Maintenance Spare Parts Risk Manager

Anticipate spare-part stockouts before they stop production.

## What it does

- Creates risk profiles for critical spare parts by company/warehouse.
- Links spare parts to equipment with minimum on-site quantities.
- Computes explainable risk snapshots from availability, lead time, criticality, and supplier alternatives.
- Generates recommendations (replenish, transfer/source, repair/refurbish, alternative supplier, review).
- **Never creates purchase orders automatically** — users decide and act in standard Odoo flows.

## Key models

- `spare.risk.profile`
- `spare.equipment.link`
- `spare.risk.snapshot`
- `spare.recommendation`
- `spare.vendor.option`

## Installation

1. Install dependencies: Maintenance, Inventory, Purchase.
2. Install module from Apps.
3. Open **Spare Risk** menu.

## Odoo versions

Targeted for 18.0, 19.0, 20.0 Community (branch-specific packaging required). This folder is the 20.0 base.

## License

OPL-1.

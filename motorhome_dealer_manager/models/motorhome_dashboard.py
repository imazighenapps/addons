# -*- coding: utf-8 -*-
"""OWL dashboard data provider (spec section 10).

``get_dashboard_data`` takes no argument and always returns the 14
frozen JSON keys of section 10.2 with their frozen types. The OWL
component adapts only the RPC envelope to the Odoo series convention.
This AbstractModel intentionally has no ACL line (spec 5.10).
"""
from datetime import timedelta

from odoo import api, fields, models

ORDER_STATES = ['draft', 'quote_accepted', 'in_workshop', 'checklist',
                'done', 'invoiced', 'cancelled']
ZONE_TYPES = ['engine', 'habitation', 'accessories']


class MotorhomeDashboard(models.AbstractModel):
    _name = 'motorhome.dashboard'
    _description = 'Motorhome Dashboard'

    @api.model
    def get_dashboard_data(self):
        company = self.env.company
        today = fields.Date.context_today(self.env.user)
        lead = company.motorhome_campaign_lead_days
        if lead is False:
            lead = 30
        limit = today + timedelta(days=lead)
        company_id = company.id

        unit_model = self.env['motorhome.unit']
        units_total = unit_model.search_count(
            [('company_id', '=', company_id)])
        units_due_soon = unit_model.search_count([
            ('company_id', '=', company_id),
            '|',
            '&',
            ('next_engine_due_date', '>=', today),
            ('next_engine_due_date', '<=', limit),
            '&',
            ('next_habitation_due_date', '>=', today),
            ('next_habitation_due_date', '<=', limit),
        ])
        units_overdue = unit_model.search_count([
            ('company_id', '=', company_id),
            '|',
            ('next_engine_due_date', '<', today),
            ('next_habitation_due_date', '<', today),
        ])

        order_model = self.env['motorhome.repair.order']
        repair_orders_by_state = {
            state: order_model.search_count([
                ('company_id', '=', company_id), ('state', '=', state)])
            for state in ORDER_STATES
        }

        zones = self.env['motorhome.repair.zone'].search([
            ('order_id.company_id', '=', company_id),
            ('is_open', '=', True),
            ('order_id.state', 'in', ['in_workshop', 'checklist']),
        ])
        repair_orders_by_zone = {zone_type: 0 for zone_type in ZONE_TYPES}
        for zone in zones:
            if zone.zone_type in repair_orders_by_zone:
                repair_orders_by_zone[zone.zone_type] += 1

        yard_model = self.env['motorhome.yard.location']
        yard_locations_total = yard_model.search_count([
            ('company_id', '=', company_id), ('active', '=', True)])
        yard_locations_occupied = yard_model.search_count([
            ('company_id', '=', company_id), ('active', '=', True),
            ('is_occupied', '=', True)])
        yard_locations_free = yard_locations_total - \
            yard_locations_occupied

        storage_contracts_active = \
            self.env['motorhome.storage.contract'].search_count([
                ('company_id', '=', company_id), ('state', '=', 'active')])

        current_month = today.strftime('%Y-%m')
        storage_drafts = self.env['account.move'].search([
            ('company_id', '=', company_id),
            ('storage_contract_id', '!=', False),
            ('storage_billing_month', '=', current_month),
            ('state', '=', 'draft'),
        ])
        storage_draft_month_amount = float(
            sum(storage_drafts.mapped('amount_total')))

        warranty_open = self.env['motorhome.warranty.claim'].search_count([
            ('company_id', '=', company_id),
            ('state', 'in', ['open', 'submitted'])])

        return {
            'generated_for_date': today.isoformat(),
            'campaign_lead_days': int(lead),
            'units_total': int(units_total),
            'units_due_soon': int(units_due_soon),
            'units_overdue': int(units_overdue),
            'repair_orders_by_state': repair_orders_by_state,
            'repair_orders_by_zone': repair_orders_by_zone,
            'yard_locations_total': int(yard_locations_total),
            'yard_locations_occupied': int(yard_locations_occupied),
            'yard_locations_free': int(yard_locations_free),
            'storage_contracts_active': int(storage_contracts_active),
            'storage_invoices_draft_month': int(len(storage_drafts)),
            'storage_draft_month_amount': storage_draft_month_amount,
            'warranty_open': int(warranty_open),
        }

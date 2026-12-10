# -*- coding: utf-8 -*-
"""AT01-AT19 acceptance tests (spec section 14, covering AC1-AC6)."""
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMotorhomeDealerManager(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        cls.today = fields.Date.context_today(env.user)
        # Company defaults must exist in older/test databases.
        vals = {}
        if not cls.company.motorhome_campaign_lead_days:
            vals['motorhome_campaign_lead_days'] = 30
        if not cls.company.motorhome_default_engine_interval_months:
            vals['motorhome_default_engine_interval_months'] = 12
        if not cls.company.motorhome_default_habitation_interval_months:
            vals['motorhome_default_habitation_interval_months'] = 12
        if vals:
            cls.company.write(vals)
        # Test income account and sale journal (spec 7.6): create when
        # the test chart of accounts does not provide them.
        income_account = env['account.account'].search([
            ('account_type', '=', 'income'),
            ('company_ids', 'in', [cls.company.id]),
        ], limit=1)
        if not income_account:
            income_vals = {
                'name': 'Motorhome Test Income',
                'code': 'MH700001',
                'account_type': 'income',
            }
            if 'company_ids' in env['account.account']._fields:
                income_vals['company_ids'] = [fields.Command.set(
                    [cls.company.id])]
            income_account = env['account.account'].create(income_vals)
        cls.income_account = income_account
        cls.company.motorhome_income_account_id = income_account
        journal = env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', cls.company.id),
        ], order='id', limit=1)
        if not journal:
            journal = env['account.journal'].create({
                'name': 'Motorhome Test Sales',
                'code': 'MHSA',
                'type': 'sale',
                'company_id': cls.company.id,
            })
        cls.sale_journal = journal
        # Second company without any Motorhome configuration.
        cls.company_b = env['res.company'].create({
            'name': 'Motorhome Test Company B',
            'currency_id': cls.company.currency_id.id,
        })
        # Active users; group membership read via real _fields below.
        cls.technician = cls._make_user(
            'mh_technician', ['base.group_user'])
        cls.simple_user = cls._make_user(
            'mh_simple', ['base.group_user',
                          'motorhome_dealer_manager.group_motorhome_user'])
        cls.manager_user = cls._make_user(
            'mh_manager', ['base.group_user',
                           'motorhome_dealer_manager.group_motorhome_manager'])
        cls.limited_user_b = cls._make_user(
            'mh_limited_b', ['base.group_user',
                             'motorhome_dealer_manager.group_motorhome_user'],
            company_ids=[cls.company_b.id], main_company=cls.company_b)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @classmethod
    def _make_user(cls, login, group_xmlids, company_ids=None,
                   main_company=None):
        env = cls.env
        group_ids = [env.ref(xmlid).id for xmlid in group_xmlids]
        users_fields = env['res.users']._fields
        groups_field = 'groups_id' if 'groups_id' in users_fields \
            else 'group_ids'
        vals = {
            'name': 'Motorhome Test %s' % login,
            'login': login,
            'active': True,
            groups_field: [fields.Command.set(group_ids)],
        }
        if company_ids is not None:
            vals['company_ids'] = [fields.Command.set(company_ids)]
        if main_company is not None:
            vals['company_id'] = main_company.id
        return env['res.users'].create(vals)

    def _user_in_group(self, user, group_xmlid):
        users_fields = self.env['res.users']._fields
        groups_field = 'groups_id' if 'groups_id' in users_fields \
            else 'group_ids'
        self.assertIn(groups_field, users_fields)
        group = self.env.ref(group_xmlid)
        return group.id in user[groups_field].ids

    def _make_partner(self, name='Test Owner', company=None):
        company = company or self.company
        return self.env['res.partner'].create({
            'name': name, 'company_id': company.id})

    def _make_unit(self, serial, owner=None, company=None, **kwargs):
        company = company or self.company
        owner = owner or self._make_partner(company=company)
        vals = {
            'serial_number': serial,
            'manufacturer': 'TestBrand',
            'model_name': 'TestModel',
            'owner_id': owner.id,
            'company_id': company.id,
        }
        vals.update(kwargs)
        return self.env['motorhome.unit'].create(vals)

    def _make_yard(self, name, company=None):
        company = company or self.company
        return self.env['motorhome.yard.location'].create({
            'name': name, 'company_id': company.id})

    def _make_order(self, unit, **kwargs):
        vals = {'unit_id': unit.id, 'company_id': unit.company_id.id}
        vals.update(kwargs)
        return self.env['motorhome.repair.order'].create(vals)

    def _make_done_order(self, unit, order_type='annual_service',
                         service_date=None):
        """Drive an order through every gate to state done."""
        order = self._make_order(
            unit, order_type=order_type,
            service_date=service_date or self.today)
        zone = self.env['motorhome.repair.zone'].create({
            'order_id': order.id, 'zone_type': 'engine',
            'sequence': 10, 'is_open': True})
        self.env['motorhome.repair.checklist.line'].create({
            'zone_id': zone.id, 'item_name': 'MH check item',
            'is_required': True, 'result': 'ok'})
        order.quote_accepted_by = 'Test Customer'
        order.action_accept_quote()
        order.action_start_workshop()
        order.action_start_checklist()
        order.action_mark_done()
        return order

    def _make_contract(self, unit, yard=None, price=85.0, start=None,
                       **kwargs):
        vals = {
            'unit_id': unit.id, 'company_id': unit.company_id.id,
            'monthly_price': price,
            'start_date': start or self.today.replace(day=1),
        }
        if yard:
            vals['yard_location_id'] = yard.id
        vals.update(kwargs)
        return self.env['motorhome.storage.contract'].create(vals)

    @staticmethod
    def _as_text(html):
        return html.decode() if isinstance(html, bytes) else html

    def _render_html(self, action, ids, data=None):
        """Portable across 18 (ids, data) and 19+ (report_ref, ids, data)."""
        try:
            result = action._render_qweb_html(
                action.report_name, ids, data)
        except TypeError:
            result = action._render_qweb_html(ids, data)
        if isinstance(result, tuple):
            result = result[0]
        return self._as_text(result)

    # ------------------------------------------------------------------
    # AT01 / AT02: serial and VIN uniqueness (AC1)
    # ------------------------------------------------------------------
    def test_at01_duplicate_serial_number(self):
        unit = self._make_unit('TEST-CELL-001')
        with self.assertRaises(ValidationError):
            self._make_unit('test-cell-001')
        self.assertEqual(
            self.env['motorhome.unit'].search_count([
                ('serial_number', '=', 'TEST-CELL-001')]), 1)
        self.assertTrue(unit.exists())
        # Duplicate inside a single batch is rejected as a whole.
        partner = self._make_partner()
        batch = [{
            'serial_number': 'TEST-CELL-BATCH',
            'manufacturer': 'TestBrand', 'model_name': 'TestModel',
            'owner_id': partner.id, 'company_id': self.company.id,
        }, {
            'serial_number': 'test-cell-batch',
            'manufacturer': 'TestBrand', 'model_name': 'TestModel',
            'owner_id': partner.id, 'company_id': self.company.id,
        }]
        with self.assertRaises(ValidationError):
            self.env['motorhome.unit'].create(batch)
        self.assertFalse(self.env['motorhome.unit'].search([
            ('serial_number', '=', 'TEST-CELL-BATCH')]))

    def test_at02_vin_uniqueness(self):
        self._make_unit('AT02-VIN-001', vin='MHVIN000001')
        with self.assertRaises(ValidationError):
            self._make_unit('AT02-VIN-002', vin='mhvin000001')
        # Several units without VIN are allowed.
        self._make_unit('AT02-NOVIN-001', vin=False)
        self._make_unit('AT02-NOVIN-002', vin=False)

    # ------------------------------------------------------------------
    # AT03a / AT03b / AT04: due dates and campaign (AC2)
    # ------------------------------------------------------------------
    def test_at03a_due_date_formula(self):
        due_base = date(2025, 3, 15)
        unit = self._make_unit(
            'AT03A-UNIT', sale_date=due_base,
            last_engine_service_date=due_base,
            last_habitation_service_date=due_base,
            engine_interval_months=12, habitation_interval_months=12)
        self.assertEqual(unit.next_engine_due_date, date(2026, 3, 15))
        self.assertEqual(unit.next_habitation_due_date, date(2026, 3, 15))

    def test_at03b_campaign_lead_30(self):
        sale_date = self.today - relativedelta(months=12) \
            + timedelta(days=30)
        unit = self._make_unit(
            'AT03B-UNIT', sale_date=sale_date,
            engine_interval_months=12, habitation_interval_months=12)
        self.assertEqual(unit.next_habitation_due_date,
                         self.today + timedelta(days=30))
        self.assertEqual(unit.habitation_due_status, 'soon')
        activity = self.env['motorhome.unit']._send_campaign_for_unit(unit)
        self.assertTrue(activity)
        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'motorhome.unit'), ('res_id', '=', unit.id)])
        self.assertEqual(len(activities), 1)
        self.assertIn('Relance', activities.summary or '')

    def test_at04_campaign_antiduplicate(self):
        sale_date = self.today - relativedelta(months=12) \
            + timedelta(days=20)
        unit = self._make_unit(
            'AT04-UNIT', sale_date=sale_date,
            engine_interval_months=12, habitation_interval_months=12)
        unit_model = self.env['motorhome.unit']
        self.assertTrue(unit_model._send_campaign_for_unit(unit))
        self.assertFalse(unit_model._send_campaign_for_unit(unit))
        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'motorhome.unit'), ('res_id', '=', unit.id)])
        self.assertEqual(len(activities), 1)
        # New due combination (deadline moved) -> new activity allowed.
        unit.write({
            'last_habitation_service_date':
                self.today - relativedelta(months=12) + timedelta(days=10)})
        self.assertTrue(unit_model._send_campaign_for_unit(unit))
        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'motorhome.unit'), ('res_id', '=', unit.id)])
        self.assertEqual(len(activities), 2)

    # ------------------------------------------------------------------
    # AT05 / AT06 / AT07 / AT08 / AT09: repair order gates (AC3)
    # ------------------------------------------------------------------
    def test_at05_quote_gate(self):
        unit = self._make_unit('AT05-UNIT')
        order = self._make_order(unit)
        with self.assertRaises(ValidationError):
            order.action_accept_quote()
        with self.assertRaises(ValidationError):
            order.action_start_workshop()
        order.quote_accepted_by = 'Marie Dupont'
        order.action_accept_quote()
        self.assertEqual(order.state, 'quote_accepted')
        self.assertTrue(order.quote_accepted_date)

    def test_at06_checklist_gate_and_deadline_update(self):
        service_date = self.today - timedelta(days=5)
        unit = self._make_unit(
            'AT06-UNIT',
            sale_date=self.today - timedelta(days=800),
            last_engine_service_date=self.today - timedelta(days=800),
            last_habitation_service_date=self.today - timedelta(days=800))
        order = self._make_order(
            unit, order_type='annual_service', service_date=service_date)
        zone = self.env['motorhome.repair.zone'].create({
            'order_id': order.id, 'zone_type': 'engine',
            'is_open': True})
        result_line = self.env['motorhome.repair.checklist.line'].create({
            'zone_id': zone.id, 'item_name': 'MH required check',
            'is_required': True})
        # A closed, incomplete zone must never block completion.
        closed_zone = self.env['motorhome.repair.zone'].create({
            'order_id': order.id, 'zone_type': 'habitation',
            'is_open': False})
        self.env['motorhome.repair.checklist.line'].create({
            'zone_id': closed_zone.id, 'item_name': 'MH ignored check',
            'is_required': True})
        order.quote_accepted_by = 'Test Customer'
        order.action_accept_quote()
        order.action_start_workshop()
        order.action_start_checklist()
        with self.assertRaises(ValidationError) as ctx:
            order.action_mark_done()
        self.assertIn('Engine', str(ctx.exception))
        self.assertEqual(order.state, 'checklist')
        result_line.result = 'ok'
        order.action_mark_done()
        self.assertEqual(order.state, 'done')
        self.assertTrue(order.date_done)
        self.assertEqual(unit.last_engine_service_date, service_date)
        self.assertEqual(
            unit.next_engine_due_date,
            service_date + relativedelta(months=12))

    def test_at07_order_totals(self):
        unit = self._make_unit('AT07-UNIT')
        order = self._make_order(unit)
        self.env['motorhome.repair.line'].create([
            {'order_id': order.id, 'line_type': 'part',
             'description': 'Part A', 'quantity': 2, 'price_unit': 25.50},
            {'order_id': order.id, 'line_type': 'labor',
             'description': 'Labor A', 'quantity': 1.5,
             'price_unit': 60.0},
        ])
        self.assertAlmostEqual(order.amount_parts, 51.0)
        self.assertAlmostEqual(order.amount_labor, 90.0)
        self.assertAlmostEqual(order.amount_total, 141.0)

    def test_at08_order_invoice_draft_unique(self):
        unit = self._make_unit('AT08-UNIT')
        order = self._make_done_order(unit)
        self.env['motorhome.repair.line'].create({
            'order_id': order.id, 'line_type': 'part',
            'description': 'AT08 part', 'quantity': 1,
            'price_unit': 10.0})
        move = order.action_create_invoice_draft()
        self.assertTrue(move)
        self.assertEqual(move.state, 'draft')
        self.assertEqual(order.invoice_id, move)
        self.assertEqual(order.state, 'invoiced')
        again = order.action_create_invoice_draft()
        self.assertEqual(again, move)
        self.assertEqual(
            self.env['account.move'].search_count(
                [('ref', '=', order.name)]), 1)
        # Without journal/income account (company B): explicit refusal.
        unit_b = self._make_unit(
            'AT08-UNIT-B', company=self.company_b,
            owner=self._make_partner(company=self.company_b))
        order_b = self._make_done_order(unit_b)
        with self.assertRaises(ValidationError):
            order_b.action_create_invoice_draft()

    def test_at09_cancellation(self):
        unit = self._make_unit('AT09-UNIT')
        order = self._make_order(unit)
        with self.assertRaises(ValidationError):
            order.action_cancel()
        order.cancellation_reason = 'Customer withdrew'
        order.action_cancel()
        self.assertEqual(order.state, 'cancelled')
        done_order = self._make_done_order(self._make_unit('AT09-UNIT-2'))
        done_order.cancellation_reason = 'Too late'
        with self.assertRaises(ValidationError):
            done_order.action_cancel()
        self.assertEqual(done_order.state, 'done')

    # ------------------------------------------------------------------
    # AT10 / AT11 / AT12: storage billing and yard occupancy (AC4, AC6)
    # ------------------------------------------------------------------
    def test_at10_storage_invoice_idempotent(self):
        unit = self._make_unit('AT10-UNIT')
        contract = self._make_contract(
            unit, yard=self._make_yard('MH-AT10-01'),
            start=date(2026, 2, 15))
        contract.action_activate()
        move1 = contract.generate_monthly_invoice('2026-03')
        move2 = contract.generate_monthly_invoice('2026-03')
        self.assertTrue(move1)
        self.assertEqual(move1, move2)
        self.assertEqual(move1.state, 'draft')
        self.assertEqual(
            self.env['account.move'].search_count([
                ('storage_contract_id', '=', contract.id),
                ('storage_billing_month', '=', '2026-03')]), 1)
        # Direct duplicate hits the SQL unique constraint.
        with self.assertRaises(IntegrityError):
            with self.cr.savepoint():
                self.env['account.move'].create({
                    'move_type': 'out_invoice',
                    'partner_id': contract.partner_id.id,
                    'company_id': contract.company_id.id,
                    'journal_id': self.sale_journal.id,
                    'invoice_date': date(2026, 3, 1),
                    'storage_contract_id': contract.id,
                    'storage_billing_month': '2026-03',
                })

    def test_at11_yard_occupancy(self):
        yard = self._make_yard('MH-AT11-01')
        unit_a = self._make_unit('AT11-UNIT-A')
        unit_b = self._make_unit('AT11-UNIT-B')
        contract_a = self._make_contract(unit_a, yard=yard)
        contract_a.action_activate()
        contract_b = self._make_contract(unit_b)
        with self.assertRaises(ValidationError):
            contract_b.write({'yard_location_id': yard.id,
                              'state': 'active'})
        self.assertEqual(contract_b.state, 'draft')
        self.assertFalse(contract_b.yard_location_id)
        # Activation towards an occupied location is also refused.
        draft_c = self._make_contract(
            self._make_unit('AT11-UNIT-C'), yard=yard)
        with self.assertRaises(ValidationError):
            draft_c.action_activate()
        self.assertEqual(draft_c.state, 'draft')
        # After suspension the location can be taken over.
        contract_a.action_suspend()
        contract_b.write({'yard_location_id': yard.id,
                          'state': 'active'})
        self.assertEqual(contract_b.state, 'active')
        self.assertTrue(yard.is_occupied)
        self.assertEqual(yard.occupied_unit_id, unit_b)

    def test_at12_winterization_tasks(self):
        # Isolated company: the demo winterization template of the main
        # company would otherwise be picked first by scope search.
        template = self.env['motorhome.checklist.template'].create({
            'name': 'MH AT12 Winter',
            'scope': 'winterization',
            'company_id': self.company_b.id,
            'item_ids': [(0, 0, {'sequence': 10, 'name': 'MH drain tanks',
                                 'is_required': True}),
                         (0, 0, {'sequence': 20, 'name': 'MH empty boiler',
                                 'is_required': True})],
        })
        self.assertTrue(template)
        contract = self._make_contract(
            self._make_unit('AT12-UNIT', company=self.company_b))
        contract.action_apply_winterization_tasks()
        winter_lines = contract.task_line_ids.filtered(
            lambda line: line.task_type == 'winterization')
        self.assertEqual(len(winter_lines), 2)
        with self.assertRaises(ValidationError):
            contract.action_apply_winterization_tasks()
        self.assertEqual(
            len(contract.task_line_ids.filtered(
                lambda line: line.task_type == 'winterization')), 2)

    # ------------------------------------------------------------------
    # AT13: warranty transitions
    # ------------------------------------------------------------------
    def test_at13_warranty_flow(self):
        unit = self._make_unit('AT13-UNIT')
        order = self._make_done_order(unit)
        claim = self.env['motorhome.warranty.claim'].create({
            'unit_id': unit.id, 'repair_order_id': order.id,
            'company_id': self.company.id, 'amount_claimed': 250.0})
        self.assertEqual(claim.state, 'open')
        claim.action_submit()
        self.assertEqual(claim.state, 'submitted')
        claim.action_accept()
        self.assertEqual(claim.state, 'accepted')
        with self.assertRaises(ValidationError):
            claim.action_reimburse()
        claim.amount_reimbursed = 200.0
        claim.action_reimburse()
        self.assertEqual(claim.state, 'reimbursed')
        self.assertEqual(claim.date_closed, self.today)

    # ------------------------------------------------------------------
    # AT14: dashboard keys and delta counters
    # ------------------------------------------------------------------
    def test_at14_dashboard(self):
        dashboard = self.env['motorhome.dashboard']
        before = dashboard.get_dashboard_data()
        expected_keys = {
            'generated_for_date', 'campaign_lead_days', 'units_total',
            'units_due_soon', 'units_overdue', 'repair_orders_by_state',
            'repair_orders_by_zone', 'yard_locations_total',
            'yard_locations_occupied', 'yard_locations_free',
            'storage_contracts_active', 'storage_invoices_draft_month',
            'storage_draft_month_amount', 'warranty_open',
        }
        self.assertEqual(set(before.keys()), expected_keys)
        self.assertIsInstance(before['generated_for_date'], str)
        self.assertIsInstance(before['campaign_lead_days'], int)
        self.assertIsInstance(before['repair_orders_by_state'], dict)
        self.assertEqual(
            set(before['repair_orders_by_state'].keys()),
            {'draft', 'quote_accepted', 'in_workshop', 'checklist',
             'done', 'invoiced', 'cancelled'})
        self.assertEqual(
            set(before['repair_orders_by_zone'].keys()),
            {'engine', 'habitation', 'accessories'})
        self.assertIsInstance(before['storage_draft_month_amount'], float)
        # Delta scenario: one soon-due unit + one active contract.
        sale_date = self.today - relativedelta(months=12) \
            + timedelta(days=15)
        self._make_unit('AT14-UNIT', sale_date=sale_date,
                        engine_interval_months=12,
                        habitation_interval_months=12)
        yard = self._make_yard('MH-AT14-01')
        contract = self._make_contract(
            self._make_unit('AT14-UNIT-2'), yard=yard)
        contract.action_activate()
        after = dashboard.get_dashboard_data()
        self.assertEqual(after['units_total'], before['units_total'] + 2)
        self.assertEqual(
            after['units_due_soon'], before['units_due_soon'] + 1)
        self.assertEqual(
            after['storage_contracts_active'],
            before['storage_contracts_active'] + 1)
        self.assertEqual(
            after['yard_locations_occupied'],
            before['yard_locations_occupied'] + 1)
        self.assertEqual(
            after['yard_locations_free'], before['yard_locations_free'])
        self.assertEqual(after['warranty_open'], before['warranty_open'])

    # ------------------------------------------------------------------
    # AT15 / AT16: multi-company and unlink rights
    # ------------------------------------------------------------------
    def test_at15_multicompany_isolation(self):
        unit_a = self._make_unit('AT15-UNIT-A')
        user_b_model = self.env['motorhome.unit'].with_user(
            self.limited_user_b)
        visible = user_b_model.search([('id', '=', unit_a.id)])
        self.assertFalse(visible)
        with self.assertRaises(AccessError):
            _ = user_b_model.browse(unit_a.id).serial_number
        with self.assertRaises(ValidationError):
            self._make_order(unit_a, company_id=self.company_b.id)

    def test_at16_unlink_rights(self):
        unit = self._make_unit('AT16-UNIT')
        with self.assertRaises(AccessError):
            self.env['motorhome.unit'].with_user(
                self.simple_user).browse(unit.id).unlink()
        self.assertTrue(unit.exists())
        manager_units = self.env['motorhome.unit'].with_user(
            self.manager_user)
        manager_units.browse(unit.id).unlink()
        self.assertFalse(unit.exists())
        # Admin is a manager-group member (users inverse of the group).
        group = self.env.ref(
            'motorhome_dealer_manager.group_motorhome_manager')
        users_field = 'user_ids' if 'user_ids' in group._fields else 'users'
        self.assertIn(users_field, group._fields)
        admin = self.env.ref('base.user_admin')
        self.assertIn(admin.id, group[users_field].ids)
        # Memberships read through the real res.users group field.
        self.assertTrue(self._user_in_group(
            self.simple_user,
            'motorhome_dealer_manager.group_motorhome_user'))
        self.assertTrue(self._user_in_group(
            self.manager_user,
            'motorhome_dealer_manager.group_motorhome_manager'))

    # ------------------------------------------------------------------
    # AT17: the 3 PDF reports (AC3/AC5)
    # ------------------------------------------------------------------
    def test_at17_reports(self):
        report_names = [
            'motorhome_dealer_manager.report_motorhome_repair_order_template',
            'motorhome_dealer_manager.report_motorhome_annual_attestation_template',
            'motorhome_dealer_manager.report_motorhome_storage_voucher_template',
        ]
        actions = {}
        for report_name in report_names:
            action = self.env['ir.actions.report'].search(
                [('report_name', '=', report_name)], limit=1)
            self.assertTrue(action, 'Missing report %s' % report_name)
            actions[report_name] = action
        unit = self._make_unit('AT17-UNIT')
        order = self._make_done_order(unit)
        self.env['motorhome.repair.line'].create({
            'order_id': order.id, 'line_type': 'part',
            'description': 'AT17 seal', 'quantity': 1,
            'price_unit': 12.0})
        html = self._render_html(
            actions[report_names[0]], order.ids)
        self.assertIn('AT17-UNIT', html)
        self.assertIn('MH check item', html)
        self.assertIn('AT17 seal', html)
        attestation_html = self._render_html(
            actions[report_names[1]], order.ids)
        self.assertIn('Attestation de révision annuelle',
                      attestation_html)
        self.assertIn('MH check item', attestation_html)
        self.assertIn('Prochaines échéances', attestation_html)
        self.assertIn('AT17-UNIT', attestation_html)
        yard = self._make_yard('MH-AT17-01')
        contract = self._make_contract(unit, yard=yard)
        contract.task_line_ids = [(0, 0, {
            'task_type': 'winterization', 'sequence': 10,
            'name': 'AT17 winter task', 'is_done': True,
            'done_date': self.today})]
        voucher_action = contract.action_print_winterization()
        self.assertEqual(voucher_action.get('type'), 'ir.actions.report')
        voucher_html = self._render_html(
            actions[report_names[2]], contract.ids,
            data={'voucher_type': 'winterization',
                  'billing_month': self.today.strftime('%Y-%m')})
        self.assertIn('MH-AT17-01', voucher_html)
        self.assertIn('AT17 winter task', voucher_html)
        # Binary PDF only when the rendering engine is available.
        try:
            try:
                pdf_result = actions[report_names[0]]._render_qweb_pdf(
                    report_names[0], order.ids, None)
            except TypeError:
                pdf_result = actions[report_names[0]]._render_qweb_pdf(
                    order.ids, None)
        except Exception:
            self.skipTest(
                'PDF binary rendering unavailable in this environment.')
        pdf = pdf_result[0] if isinstance(pdf_result, tuple) \
            else pdf_result
        if isinstance(pdf, str):
            pdf = pdf.encode()
        if pdf[:4] != b'%PDF':
            self.skipTest('PDF binary rendering unavailable in this '
                          'environment (HTML fallback returned).')

    # ------------------------------------------------------------------
    # AT18: views load without error (AC5)
    # ------------------------------------------------------------------
    def test_at18_views(self):
        def get_views(model, view_types):
            result = self.env[model].get_views(
                [(False, view_type) for view_type in view_types])
            return result['views']

        unit_views = get_views(
            'motorhome.unit', ['list', 'form', 'kanban'])
        self.assertNotIn('<tree', unit_views['list']['arch'])
        self.assertIn('serial_number', unit_views['form']['arch'])
        order_views = get_views(
            'motorhome.repair.order',
            ['list', 'form', 'kanban', 'calendar'])
        self.assertNotIn('<tree', order_views['list']['arch'])
        self.assertIn('date_stop', order_views['calendar']['arch'])
        self.assertIn('service_date',
                      order_views['calendar']['arch'])
        self.assertIn('group_by', order_views['kanban']['arch'])
        self.assertIn('state', order_views['kanban']['arch'])
        contract_views = get_views(
            'motorhome.storage.contract',
            ['list', 'form', 'calendar'])
        self.assertNotIn('<tree', contract_views['list']['arch'])
        self.assertIn('start_date', contract_views['calendar']['arch'])
        yard_views = get_views(
            'motorhome.yard.location', ['list', 'kanban'])
        self.assertNotIn('<tree', yard_views['list']['arch'])

    # ------------------------------------------------------------------
    # AT19: clean install footprint (AC5)
    # ------------------------------------------------------------------
    def test_at19_installation_footprint(self):
        module = self.env['ir.module.module'].search([
            ('name', '=', 'motorhome_dealer_manager')], limit=1)
        self.assertTrue(module)
        self.assertEqual(module.state, 'installed')
        view_data = self.env['ir.model.data'].search([
            ('module', '=', 'motorhome_dealer_manager'),
            ('model', '=', 'ir.ui.view')])
        views = self.env['ir.ui.view'].browse(view_data.mapped('res_id'))
        forbidden_models = {'sale.order', 'stock.picking', 'account.move'}
        inherited_models = {
            view.inherit_id.model for view in views if view.inherit_id}
        self.assertFalse(inherited_models & forbidden_models)
        # The only core view inheritance is the company form extension.
        self.assertIn('res.company', inherited_models)

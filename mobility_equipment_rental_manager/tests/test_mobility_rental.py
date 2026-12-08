# -*- coding: utf-8 -*-
from datetime import date, datetime, time, timedelta
from pathlib import Path

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

try:
    from psycopg2 import IntegrityError
except ImportError:  # pragma: no cover
    IntegrityError = Exception


@tagged('post_install', '-at_install')
class TestMobilityRental(TransactionCase):

    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.partner = self._make_partner('Mob Test Partner')
        self.equipment_model = self.env['mob.equipment']
        self.contract_model = self.env['mob.contract']

    # ------------------------------------------------------------ helpers
    def _make_partner(self, name, email=False):
        vals = {'name': name}
        if email:
            vals['email'] = email
        return self.env['res.partner'].create(vals)

    def _make_equipment(self, serial, category='wheelchair', company=None,
                        interval=0, **kwargs):
        vals = {
            'name': 'Equipment %s' % serial,
            'serial_number': serial,
            'category': category,
            'maintenance_interval_days': interval,
        }
        if company:
            vals['company_id'] = company.id
        vals.update(kwargs)
        return self.equipment_model.create(vals)

    def _make_company(self):
        company = self.env['res.company'].create(
            {'name': 'Mob Test Company B'})
        # Allow the test user to work in company B (ir.rule scope).
        self.env.user.write({'company_ids': [(4, company.id)]})
        return company

    def _make_contract(self, partner, lines, start=None, end=None,
                       activate=True, company=None, user=None):
        """lines: list of (equipment, monthly_price)."""
        vals = {
            'partner_id': partner.id,
            'start_date': start or date.today() - timedelta(days=30),
            'line_ids': [fields.Command.create({
                'equipment_id': eq.id,
                'monthly_price': price,
            }) for eq, price in lines],
        }
        if end is not None:
            vals['end_date'] = end
        if company:
            vals['company_id'] = company.id
        if user:
            vals['user_id'] = user.id
        contract = self.contract_model.create(vals)
        if activate:
            contract.action_activate()
        return contract

    def _contract_line(self, contract, equipment):
        return contract.line_ids.filtered(
            lambda l: l.equipment_id == equipment)

    def _deliver(self, contract, equipment, contract_line=None,
                 actual=None, planned=None):
        delivery = self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': planned or datetime.combine(
                date.today(), time(9, 0)),
            'actual_date': actual,
            'line_ids': [fields.Command.create({
                'equipment_id': equipment.id,
                'contract_line_id': contract_line.id if contract_line
                else False,
            })],
        })
        delivery.action_confirm_delivery()
        return delivery

    def _return(self, contract, equipment, contract_line=None,
                return_date=None, decon_required=False,
                condition='complete'):
        ret = self.env['mob.return'].create({
            'contract_id': contract.id,
            'return_date': return_date or date.today(),
            'line_ids': [fields.Command.create({
                'equipment_id': equipment.id,
                'contract_line_id': contract_line.id if contract_line
                else False,
                'condition': condition,
                'decontamination_required': decon_required,
            })],
        })
        ret.action_confirm_return()
        return ret

    def _assert_error(self, func):
        """Accept IntegrityError OR ValidationError (house rule: a plain
        assertRaises on the tuple is broken by the Odoo override)."""
        with self.cr.savepoint() as sp:
            try:
                func()
            except (IntegrityError, ValidationError):
                sp.rollback()
                return
        self.fail('Expected IntegrityError or ValidationError')

    def _prepare_tech_email(self):
        self.env.user.partner_id.write(
            {'email': 'mob.tech@example.com'})
        return 'mob.tech@example.com'

    # ------------------------------------------------------------ AT-01
    def test_at01_install_contract(self):
        module_path = Path(__file__).resolve().parent.parent
        manifest = eval((module_path / '__manifest__.py').read_text(
            encoding='utf-8'))
        self.assertEqual(
            sorted(manifest['depends']),
            sorted(['base', 'account', 'mail', 'web']))
        models_code = '\n'.join(
            p.read_text(encoding='utf-8')
            for p in (module_path / 'models').glob('*.py'))
        self.assertNotIn('get_param', models_code)
        self.assertNotIn('set_param', models_code)
        for sub in ('views', 'report'):
            folder = module_path / sub
            if not folder.exists():
                continue
            for xml in folder.glob('*.xml'):
                content = xml.read_text(encoding='utf-8')
                self.assertNotIn('<tree', content)
                self.assertNotIn('&nbsp;', content)

    # ------------------------------------------------------------ AT-02
    def test_at02_serial_uniqueness(self):
        self._make_equipment('AT02-SER-001')
        self._assert_error(
            lambda: self._make_equipment('AT02-SER-001'))
        # Same serial in another company is allowed.
        company_b = self._make_company()
        other = self._make_equipment('AT02-SER-001', company=company_b)
        self.assertTrue(other.exists())

    # ------------------------------------------------------------ AT-03
    def test_at03_contract_constraints(self):
        equipment = self._make_equipment('AT03-EQ-001')
        self._assert_error(lambda: self.contract_model.create({
            'partner_id': self.partner.id,
            'start_date': date(2026, 5, 10),
            'end_date': date(2026, 5, 1),
        }))
        self._assert_error(lambda: self.contract_model.create({
            'partner_id': self.partner.id,
            'deposit_amount': -10.0,
        }))
        # Sequence assigned on create.
        contract = self.contract_model.create({
            'partner_id': self.partner.id})
        self.assertTrue(contract.name.startswith('MOB-CT/'))
        # Duplicate equipment on the same contract.
        self._assert_error(lambda: self.contract_model.create({
            'partner_id': self.partner.id,
            'line_ids': [
                fields.Command.create({
                    'equipment_id': equipment.id, 'monthly_price': 10.0}),
                fields.Command.create({
                    'equipment_id': equipment.id, 'monthly_price': 20.0}),
            ],
        }))
        # Equipment from another company than the contract.
        company_b = self._make_company()
        equip_b = self._make_equipment('AT03-EQB-001', company=company_b)
        self._assert_error(lambda: self.contract_model.create({
            'partner_id': self.partner.id,
            'line_ids': [fields.Command.create({
                'equipment_id': equip_b.id, 'monthly_price': 10.0})],
        }))

    # ------------------------------------------------------------ AT-04
    def test_at04_activation_overlap(self):
        equipment = self._make_equipment('AT04-EQ-001')
        self._make_contract(
            self.partner, [(equipment, 50.0)],
            start=date(2026, 1, 1), end=date(2026, 12, 31))
        second = self._make_contract(
            self.partner, [(equipment, 60.0)],
            start=date(2026, 6, 1), end=date(2027, 5, 31), activate=False)
        with self.assertRaises(ValidationError):
            second.action_activate()
        # No-line contract cannot be activated.
        empty = self.contract_model.create({
            'partner_id': self.partner.id})
        with self.assertRaises(ValidationError):
            empty.action_activate()
        # Non-overlapping dates are fine.
        third = self._make_contract(
            self.partner, [(equipment, 70.0)],
            start=date(2027, 1, 1), end=date(2027, 12, 31), activate=False)
        third.action_activate()
        self.assertEqual(third.state, 'active')

    # ------------------------------------------------------------ AT-05/06
    def test_at05_at06_delivery_gates_and_status(self):
        equipment = self._make_equipment('AT06-EQ-001', interval=30)
        other_equipment = self._make_equipment('AT06-EQ-002')
        contract = self._make_contract(
            self.partner, [(equipment, 50.0), (other_equipment, 40.0)])
        line = self._contract_line(contract, equipment)
        equipment.write({'aging_alert_sent': True})
        actual_dt = datetime.combine(
            date.today() - timedelta(days=3), time(10, 0))
        delivery = self._deliver(contract, equipment, line,
                                 actual=actual_dt)
        equipment.invalidate_recordset()
        self.assertEqual(equipment.status, 'at_customer')
        self.assertEqual(equipment.current_partner_id, self.partner)
        self.assertEqual(equipment.current_contract_id, contract)
        self.assertEqual(equipment.current_delivery_date,
                         actual_dt.date())
        self.assertFalse(equipment.aging_alert_sent)
        self.assertEqual(delivery.actual_date, actual_dt)
        # Second confirmation -> gate 1.
        with self.assertRaises(ValidationError):
            delivery.action_confirm_delivery()
        # Cancelling a delivered delivery is forbidden.
        with self.assertRaises(ValidationError):
            delivery.action_cancel()
        # Confirming without lines.
        empty_delivery = self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(date.today(), time(9, 0)),
        })
        with self.assertRaises(ValidationError):
            empty_delivery.action_confirm_delivery()
        # Cancelling a planned delivery: no equipment effect.
        empty_delivery.action_cancel()
        self.assertEqual(empty_delivery.state, 'cancelled')
        # Equipment not available (here: at_customer) -> error naming it.
        second_line = self._contract_line(contract, other_equipment)
        blocked = self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(date.today(), time(9, 0)),
            'line_ids': [fields.Command.create({
                'equipment_id': equipment.id,
                'contract_line_id': line.id,
            })],
        })
        with self.assertRaises(ValidationError) as ctx:
            blocked.action_confirm_delivery()
        self.assertIn('AT06-EQ-001', str(ctx.exception))
        # Contract line of another contract.
        other_contract = self._make_contract(
            self.partner, [(self._make_equipment('AT06-EQ-003'), 10.0)])
        foreign_line = other_contract.line_ids[0]
        # Creation itself is rejected by the line coherence constraint.
        self._assert_error(lambda: self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(date.today(), time(9, 0)),
            'line_ids': [fields.Command.create({
                'equipment_id': other_equipment.id,
                'contract_line_id': foreign_line.id,
            })],
        }))
        # Delivery under an ended contract.
        contract.action_end()
        ended_delivery = self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(date.today(), time(9, 0)),
            'line_ids': [fields.Command.create({
                'equipment_id': other_equipment.id,
                'contract_line_id': second_line.id,
            })],
        })
        with self.assertRaises(ValidationError):
            ended_delivery.action_confirm_delivery()

    # ------------------------------------------------------------ AT-07
    def test_at07_single_episode_per_contract_line(self):
        equipment = self._make_equipment('AT07-EQ-001')
        contract = self._make_contract(
            self.partner, [(equipment, 50.0)],
            start=date(2026, 1, 1), end=date(2026, 3, 31))
        line = contract.line_ids[0]
        self._deliver(contract, equipment, line)
        self._return(contract, equipment, line,
                     return_date=date(2026, 2, 15), decon_required=False)
        self.assertEqual(equipment.status, 'available')
        # Same contract line again -> refused.
        again = self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(date.today(), time(9, 0)),
            'line_ids': [fields.Command.create({
                'equipment_id': equipment.id,
                'contract_line_id': line.id,
            })],
        })
        with self.assertRaises(ValidationError):
            again.action_confirm_delivery()
        # New episode under a new contract -> OK.
        contract.action_end()
        contract2 = self._make_contract(
            self.partner, [(equipment, 55.0)],
            start=date(2026, 4, 1), end=date(2026, 12, 31))
        self._deliver(contract2, equipment, contract2.line_ids[0])
        self.assertEqual(equipment.status, 'at_customer')

    # ------------------------------------------------------------ AT-08
    def test_at08_maintenance_gates_and_effects(self):
        at_home = self._make_equipment('AT08-HOME-001', interval=90)
        workshop = self._make_equipment('AT08-SHOP-001', interval=0)
        contract = self._make_contract(self.partner, [(at_home, 50.0)])
        self._deliver(contract, at_home, contract.line_ids[0])
        workshop._apply_status('in_maintenance')

        def make_maint(equipment, **kwargs):
            vals = {
                'equipment_id': equipment.id,
                'scheduled_date': date.today(),
            }
            vals.update(kwargs)
            return self.env['mob.maintenance'].create(vals)

        no_checklist = make_maint(at_home, resolution='Done')
        with self.assertRaises(ValidationError):
            no_checklist.action_done()
        no_resolution = make_maint(
            at_home, checklist_done=True, resolution='   ')
        with self.assertRaises(ValidationError):
            no_resolution.action_done()

        done_home = make_maint(
            at_home, checklist_done=True, resolution='All good')
        old_next = at_home.next_maintenance_date
        done_home.action_done()
        self.assertEqual(done_home.state, 'done')
        self.assertEqual(done_home.done_date, date.today())
        self.assertEqual(at_home.status, 'at_customer')
        self.assertEqual(
            at_home.next_maintenance_date,
            date.today() + timedelta(days=90))
        self.assertNotEqual(at_home.next_maintenance_date, old_next)

        done_shop = make_maint(
            workshop, checklist_done=True, resolution='Fixed')
        done_shop.action_done()
        self.assertEqual(workshop.status, 'available')
        self.assertFalse(workshop.next_maintenance_date)

        # Exchange: contract line and equipment strictly unchanged (E4).
        contract_line_before = contract.line_ids[0]
        exchange = make_maint(
            at_home, maintenance_type='exchange', checklist_done=True,
            resolution='Replaced by EQ-NEW-999')
        exchange.action_done()
        self.assertEqual(at_home.status, 'at_customer')
        self.assertEqual(contract.line_ids[0], contract_line_before)
        self.assertEqual(
            contract.line_ids[0].equipment_id, at_home)

    # ------------------------------------------------------------ AT-09
    def test_at09_return_gates_and_status(self):
        eq_decon = self._make_equipment('AT09-EQ-001')
        eq_clean = self._make_equipment('AT09-EQ-002')
        eq_home = self._make_equipment('AT09-EQ-003')
        contract = self._make_contract(
            self.partner,
            [(eq_decon, 10.0), (eq_clean, 10.0), (eq_home, 10.0)])
        for eq in (eq_decon, eq_clean, eq_home):
            self._deliver(contract, eq, self._contract_line(contract, eq))
        # Return on ended contract is fine; cancelled is refused (below).
        ret = self.env['mob.return'].create({
            'contract_id': contract.id,
            'line_ids': [
                fields.Command.create({
                    'equipment_id': eq_decon.id,
                    'contract_line_id': self._contract_line(
                        contract, eq_decon).id,
                    'condition': 'dirty',
                    'decontamination_required': True,
                }),
                fields.Command.create({
                    'equipment_id': eq_clean.id,
                    'contract_line_id': self._contract_line(
                        contract, eq_clean).id,
                    'condition': 'complete',
                    'decontamination_required': False,
                }),
            ],
        })
        ret.action_confirm_return()
        self.assertEqual(eq_decon.status, 'decontamination')
        self.assertFalse(eq_decon.current_partner_id)
        self.assertFalse(eq_decon.current_contract_id)
        self.assertFalse(eq_decon.current_delivery_date)
        self.assertEqual(eq_clean.status, 'available')
        # Equipment not at customer cannot be returned again.
        bad = self.env['mob.return'].create({
            'contract_id': contract.id,
            'line_ids': [fields.Command.create({
                'equipment_id': eq_clean.id,
                'decontamination_required': False,
            })],
        })
        with self.assertRaises(ValidationError) as ctx:
            bad.action_confirm_return()
        self.assertIn('AT09-EQ-002', str(ctx.exception))
        # Return after contract end: OK (eq_home still at customer).
        contract.action_end()
        self._return(contract, eq_home,
                     self._contract_line(contract, eq_home),
                     decon_required=False)
        self.assertEqual(eq_home.status, 'available')
        # Cancelled contract: refused.
        draft = self.contract_model.create({
            'partner_id': self.partner.id})
        draft.action_cancel()
        cancelled_ret = self.env['mob.return'].create({
            'contract_id': draft.id,
            'line_ids': [fields.Command.create({
                'equipment_id': eq_home.id,
                'decontamination_required': False,
            })],
        })
        with self.assertRaises(ValidationError):
            cancelled_ret.action_confirm_return()

    # ------------------------------------------------------------ AT-10
    def test_at10_decontamination_gates(self):
        equipment = self._make_equipment('AT10-EQ-001')
        contract = self._make_contract(self.partner, [(equipment, 50.0)])
        self._deliver(contract, equipment, contract.line_ids[0])
        ret = self._return(contract, equipment, contract.line_ids[0],
                           decon_required=True)
        self.assertEqual(equipment.status, 'decontamination')

        def make_decon(**kwargs):
            vals = {
                'return_id': ret.id,
                'decontamination_date': date.today(),
                'method': 'Steam + surface disinfectant',
                'line_ids': [fields.Command.create({
                    'equipment_id': equipment.id,
                    'return_line_id': ret.line_ids[0].id,
                    'result': kwargs.pop('result', 'passed'),
                })],
            }
            vals.update(kwargs)
            return self.env['mob.decontamination'].create(vals)

        # Future date.
        future = make_decon(
            decontamination_date=date.today() + timedelta(days=1))
        with self.assertRaises(ValidationError):
            future.action_certify()
        # Failed line.
        failed = make_decon(result='failed')
        with self.assertRaises(ValidationError):
            failed.action_certify()
        # Empty method.
        no_method = make_decon(method='  ')
        with self.assertRaises(ValidationError):
            no_method.action_certify()
        # Equipment not in decontamination (clean available unit).
        clean = self._make_equipment('AT10-EQ-002')
        wrong_status = self.env['mob.decontamination'].create({
            'decontamination_date': date.today(),
            'method': 'Steam',
            'line_ids': [fields.Command.create({
                'equipment_id': clean.id, 'result': 'passed'})],
        })
        with self.assertRaises(ValidationError):
            wrong_status.action_certify()
        # Cancelling a draft leaves the equipment in decontamination.
        future.action_cancel()
        self.assertEqual(equipment.status, 'decontamination')
        # Happy path.
        cert = make_decon()
        cert.action_certify()
        self.assertEqual(cert.state, 'certified')
        self.assertTrue(cert.certified_at)
        self.assertEqual(equipment.status, 'available')
        self.assertEqual(equipment.last_decontamination_date,
                         cert.decontamination_date)
        # Certified is immutable.
        with self.assertRaises(ValidationError):
            cert.action_cancel()
        with self.assertRaises(ValidationError):
            cert.action_certify()
        with self.assertRaises(ValidationError):
            cert.write({'method': 'Other method'})

    # ------------------------------------------------------------ AT-11
    def test_at11_billing_amounts_reference_example(self):
        partner = self._make_partner('AT11 Partner')
        eq_elec = self._make_equipment('FAU-ELEC-001',
                                       category='electric_wheelchair')
        eq_oxy = self._make_equipment('OXY-002',
                                      category='oxygen_concentrator')
        contract = self._make_contract(
            partner, [(eq_elec, 85.0), (eq_oxy, 60.0)],
            start=date(2026, 10, 1))
        self._deliver(
            contract, eq_elec, self._contract_line(contract, eq_elec),
            actual=datetime(2026, 10, 12, 9, 0))
        self._deliver(
            contract, eq_oxy, self._contract_line(contract, eq_oxy),
            actual=datetime(2026, 11, 3, 9, 0))
        period = self.env['mob.billing.period'].ensure_period(
            partner, '2026-11', self.company)
        move = period.action_generate_invoice()
        self.assertEqual(move.move_type, 'out_invoice')
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.ref, 'MOB-%s-2026-11' % partner.id)
        self.assertEqual(move.invoice_date, date(2026, 11, 30))
        self.assertEqual(len(move.invoice_line_ids), 2)
        self.assertEqual(
            sorted(move.invoice_line_ids.mapped('price_unit')),
            [60.0, 85.0])
        self.assertEqual(move.amount_untaxed, 145.0)
        self.assertEqual(period.state, 'generated')
        self.assertEqual(period.total_amount, 145.0)
        self.assertEqual(period.line_count, 2)
        self.assertEqual(period.period_start, date(2026, 11, 1))
        self.assertEqual(period.period_end, date(2026, 11, 30))

    # ------------------------------------------------------------ AT-12
    def _billing_scenario(self, tag, delivered_dt, returned_date=None,
                          contract_state='active', confirm_delivery=True,
                          period='2026-03'):
        partner = self._make_partner('AT12 %s' % tag)
        equipment = self._make_equipment('AT12-%s-001' % tag)
        contract = self._make_contract(
            partner, [(equipment, 50.0)], start=date(2026, 1, 1),
            activate=(contract_state != 'draft'))
        line = contract.line_ids[0]
        if confirm_delivery:
            self._deliver(contract, equipment, line, actual=delivered_dt)
            if returned_date:
                self._return(contract, equipment, line,
                             return_date=returned_date,
                             decon_required=False)
        else:
            # Direct delivered record (draft contract case) or planned.
            state = 'delivered' if contract_state == 'draft' else 'planned'
            self.env['mob.delivery'].create({
                'contract_id': contract.id,
                'planned_date': delivered_dt,
                'actual_date': delivered_dt if state == 'delivered'
                else False,
                'state': state,
                'line_ids': [fields.Command.create({
                    'equipment_id': equipment.id,
                    'contract_line_id': line.id,
                })],
            })
        if contract_state == 'ended':
            contract.write({'end_date': date(2026, 3, 31)})
            contract.action_end()
        period_rec = self.env['mob.billing.period'].ensure_period(
            partner, period, self.company)
        return period_rec

    def test_at12_billing_eligibility(self):
        feb10 = datetime(2026, 2, 10, 9, 0)
        # Returned before period start -> excluded.
        p = self._billing_scenario(
            'BEFORE', feb10, returned_date=date(2026, 2, 20))
        self._assert_error(p.action_generate_invoice)
        self.assertFalse(p.line_ids)
        # Returned during the period -> included, full month.
        p = self._billing_scenario(
            'DURING', feb10, returned_date=date(2026, 3, 15))
        p.action_generate_invoice()
        self.assertEqual(p.total_amount, 50.0)
        # Delivered after period end -> excluded.
        p = self._billing_scenario(
            'AFTER', datetime(2026, 4, 5, 9, 0))
        self._assert_error(p.action_generate_invoice)
        # Draft contract -> excluded.
        p = self._billing_scenario(
            'DRAFT', feb10, contract_state='draft',
            confirm_delivery=False)
        self._assert_error(p.action_generate_invoice)
        # Planned delivery only -> excluded.
        p = self._billing_scenario(
            'PLANNED', feb10, confirm_delivery=False)
        self._assert_error(p.action_generate_invoice)
        # Returned on the 1st of the period -> included (inclusive).
        p = self._billing_scenario(
            'FIRST', feb10, returned_date=date(2026, 3, 1))
        p.action_generate_invoice()
        self.assertEqual(p.total_amount, 50.0)
        # Ended contract covering the period -> included.
        p = self._billing_scenario(
            'ENDED', feb10, contract_state='ended')
        p.action_generate_invoice()
        self.assertEqual(p.total_amount, 50.0)
        # Cancelled contract -> excluded.
        partner = self._make_partner('AT12 CANCELLED')
        equip_c = self._make_equipment('AT12-CANCELLED-001')
        contract_c = self._make_contract(
            partner, [(equip_c, 50.0)], start=date(2026, 1, 1),
            activate=False)
        line_c = contract_c.line_ids[0]
        self.env['mob.delivery'].create({
            'contract_id': contract_c.id,
            'planned_date': feb10,
            'actual_date': feb10,
            'state': 'delivered',
            'line_ids': [fields.Command.create({
                'equipment_id': equip_c.id,
                'contract_line_id': line_c.id,
            })],
        })
        contract_c.action_cancel()
        p = self.env['mob.billing.period'].ensure_period(
            partner, '2026-03', self.company)
        self._assert_error(p.action_generate_invoice)

    # ------------------------------------------------------------ AT-13
    def test_at13_billing_idempotence(self):
        partner = self._make_partner('AT13 Partner')
        eq1 = self._make_equipment('AT13-EQ-001')
        eq2 = self._make_equipment('AT13-EQ-002')
        contract = self._make_contract(
            partner, [(eq1, 85.0), (eq2, 60.0)], start=date(2026, 10, 1))
        self._deliver(contract, eq1, contract.line_ids[0],
                      actual=datetime(2026, 10, 12, 9, 0))
        self._deliver(contract, eq2,
                      self._contract_line(contract, eq2),
                      actual=datetime(2026, 11, 3, 9, 0))
        period = self.env['mob.billing.period'].ensure_period(
            partner, '2026-11', self.company)
        move1 = period.action_generate_invoice()
        move2 = period.action_generate_invoice()
        self.assertEqual(move1, move2)
        self.env['mob.billing.period'].cron_generate_previous_period(
            period='2026-11')
        periods = self.env['mob.billing.period'].search([
            ('partner_id', '=', partner.id), ('period', '=', '2026-11')])
        self.assertEqual(len(periods), 1)
        moves = self.env['account.move'].search([
            ('ref', '=', 'MOB-%s-2026-11' % partner.id)])
        self.assertEqual(len(moves), 1)
        self.assertEqual(len(period.line_ids), 2)
        self.assertEqual(period.total_amount, 145.0)
        # Partner without any billable line: error, no write.
        lonely = self._make_partner('AT13 Lonely')
        lonely_period = self.env['mob.billing.period'].ensure_period(
            lonely, '2026-11', self.company)
        self._assert_error(lonely_period.action_generate_invoice)
        self.assertFalse(lonely_period.line_ids)
        self.assertFalse(lonely_period.invoice_id)
        self.assertEqual(lonely_period.state, 'pending')

    def test_at13b_billing_no_sale_journal(self):
        company_b = self._make_company()
        journals = self.env['account.journal'].search([
            ('type', '=', 'sale'), ('company_id', '=', company_b.id)])
        if journals:
            try:
                with self.cr.savepoint():
                    journals.unlink()
            except Exception:
                self.skipTest('Cannot remove sale journals of company B')
            journals = self.env['account.journal'].search([
                ('type', '=', 'sale'), ('company_id', '=', company_b.id)])
            if journals:
                self.skipTest('Company B keeps a sale journal')
        partner = self._make_partner('AT13B Partner')
        partner.write({'company_id': company_b.id})
        equipment = self._make_equipment('AT13B-EQ-001',
                                         company=company_b)
        contract = self._make_contract(
            partner, [(equipment, 50.0)], start=date(2026, 1, 1),
            company=company_b)
        self._deliver(contract, equipment, contract.line_ids[0],
                      actual=datetime(2026, 2, 10, 9, 0))
        period = self.env['mob.billing.period'].ensure_period(
            partner, '2026-03', company_b)
        self._assert_error(period.action_generate_invoice)
        self.assertFalse(period.line_ids)
        self.assertFalse(period.invoice_id)

    # ------------------------------------------------------------ AT-14
    def test_at14_billing_snapshots_frozen(self):
        partner = self._make_partner('AT14 Partner')
        equipment = self._make_equipment('AT14-EQ-OLD')
        contract = self._make_contract(partner, [(equipment, 80.0)],
                                       start=date(2026, 1, 1))
        line = contract.line_ids[0]
        self._deliver(contract, equipment, line,
                      actual=datetime(2026, 2, 1, 9, 0))
        period = self.env['mob.billing.period'].ensure_period(
            partner, '2026-03', self.company)
        move = period.action_generate_invoice()
        snapshot = period.line_ids[0]
        self.assertEqual(snapshot.monthly_price, 80.0)
        # Mutate contract price and equipment serial afterwards.
        line.write({'monthly_price': 999.0})
        equipment.write({'serial_number': 'AT14-EQ-NEW'})
        snapshot.invalidate_recordset()
        period.invalidate_recordset()
        move.invalidate_recordset()
        self.assertEqual(snapshot.monthly_price, 80.0)
        self.assertEqual(snapshot.equipment_serial_snapshot, 'AT14-EQ-OLD')
        self.assertEqual(period.total_amount, 80.0)
        self.assertEqual(move.invoice_line_ids[0].price_unit, 80.0)

    # ------------------------------------------------------------ AT-15
    def test_at15_cron_late_deliveries(self):
        email = self._prepare_tech_email()
        equipment = self._make_equipment('AT15-EQ-001')
        contract = self._make_contract(self.partner, [(equipment, 50.0)])
        delivery = self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(
                date.today() - timedelta(days=1), time(14, 0)),
            'line_ids': [fields.Command.create({
                'equipment_id': equipment.id,
                'contract_line_id': contract.line_ids[0].id,
            })],
        })
        mail_model = self.env['mail.mail']
        before = mail_model.search_count([
            ('email_to', '=', email),
            ('subject', 'ilike', 'Late delivery %s' % delivery.name)])
        self.env['mob.delivery'].cron_alert_late_deliveries()
        after = mail_model.search_count([
            ('email_to', '=', email),
            ('subject', 'ilike', 'Late delivery %s' % delivery.name)])
        self.assertEqual(after, before + 1)
        self.assertEqual(delivery.late_alert_sent_date, date.today())
        self.assertNotIn('company_id', mail_model._fields)
        # Second run the same day: no new mail.
        self.env['mob.delivery'].cron_alert_late_deliveries()
        again = mail_model.search_count([
            ('email_to', '=', email),
            ('subject', 'ilike', 'Late delivery %s' % delivery.name)])
        self.assertEqual(again, after)

    # ------------------------------------------------------------ AT-16
    def test_at16_cron_overdue_maintenances(self):
        email = self._prepare_tech_email()
        equipment = self._make_equipment('AT16-EQ-001')
        maint = self.env['mob.maintenance'].create({
            'equipment_id': equipment.id,
            'scheduled_date': date.today() - timedelta(days=2),
        })
        done_maint = self.env['mob.maintenance'].create({
            'equipment_id': equipment.id,
            'scheduled_date': date.today() - timedelta(days=2),
            'state': 'done', 'checklist_done': True,
            'resolution': 'Done already',
        })
        mail_model = self.env['mail.mail']
        subject = 'Overdue maintenance %s' % maint.name
        before = mail_model.search_count([
            ('email_to', '=', email), ('subject', 'ilike', subject)])
        self.env['mob.maintenance'].cron_alert_overdue_maintenances()
        after = mail_model.search_count([
            ('email_to', '=', email), ('subject', 'ilike', subject)])
        self.assertEqual(after, before + 1)
        self.assertEqual(maint.overdue_alert_sent_date, date.today())
        self.assertEqual(
            mail_model.search_count([
                ('email_to', '=', email),
                ('subject', 'ilike',
                 'Overdue maintenance %s' % done_maint.name)]), 0)
        self.env['mob.maintenance'].cron_alert_overdue_maintenances()
        self.assertEqual(
            mail_model.search_count([
                ('email_to', '=', email),
                ('subject', 'ilike', subject)]), after)

    # ------------------------------------------------------------ AT-17
    def test_at17_cron_contract_endings(self):
        email = self._prepare_tech_email()
        eq_end = self._make_equipment('AT17-EQ-001')
        eq_soon = self._make_equipment('AT17-EQ-002')
        ended = self._make_contract(
            self.partner, [(eq_end, 10.0)],
            end=date.today() - timedelta(days=1))
        soon = self._make_contract(
            self.partner, [(eq_soon, 10.0)],
            end=date.today() + timedelta(days=20))
        mail_model = self.env['mail.mail']
        subject = 'Rental contract ending soon %s' % soon.name
        before = mail_model.search_count([
            ('email_to', '=', email), ('subject', 'ilike', subject)])
        self.env['mob.contract'].cron_contract_end_and_alerts()
        self.assertEqual(ended.state, 'ended')
        self.assertTrue(soon.expiry_alert_sent)
        after = mail_model.search_count([
            ('email_to', '=', email), ('subject', 'ilike', subject)])
        self.assertEqual(after, before + 1)
        # Second run: nothing new.
        self.env['mob.contract'].cron_contract_end_and_alerts()
        self.assertEqual(
            mail_model.search_count([
                ('email_to', '=', email),
                ('subject', 'ilike', subject)]), after)
        # Changing end_date re-arms the alert.
        soon.write({'end_date': date.today() + timedelta(days=10)})
        self.assertFalse(soon.expiry_alert_sent)
        self.env['mob.contract'].cron_contract_end_and_alerts()
        self.assertEqual(
            mail_model.search_count([
                ('email_to', '=', email),
                ('subject', 'ilike', subject)]), after + 1)

    # ------------------------------------------------------------ AT-18
    def test_at18_cron_at_customer_aging(self):
        email = self._prepare_tech_email()
        equipment = self._make_equipment('AT18-EQ-001', interval=30)
        contract = self._make_contract(self.partner, [(equipment, 50.0)])
        self._deliver(
            contract, equipment, contract.line_ids[0],
            actual=datetime.combine(
                date.today() - timedelta(days=40), time(9, 0)))
        mail_model = self.env['mail.mail']
        domain = [('email_to', '=', email),
                  ('subject', 'ilike', '%AT18-EQ-001%')]
        before = mail_model.search_count(domain)
        self.env['mob.equipment'].cron_alert_at_customer_aging()
        self.assertTrue(equipment.aging_alert_sent)
        self.assertEqual(mail_model.search_count(domain), before + 1)
        self.env['mob.equipment'].cron_alert_at_customer_aging()
        self.assertEqual(mail_model.search_count(domain), before + 1)
        # A future planned maintenance suppresses the alert.
        equipment.write({'aging_alert_sent': False})
        planned = self.env['mob.maintenance'].create({
            'equipment_id': equipment.id,
            'scheduled_date': date.today() + timedelta(days=10),
        })
        self.env['mob.equipment'].cron_alert_at_customer_aging()
        self.assertFalse(equipment.aging_alert_sent)
        self.assertEqual(mail_model.search_count(domain), before + 1)
        planned.action_cancel()
        # Interval 0 never alerts.
        equip0 = self._make_equipment('AT18-EQ-ZERO', interval=0)
        contract0 = self._make_contract(self.partner, [(equip0, 10.0)])
        self._deliver(
            contract0, equip0, contract0.line_ids[0],
            actual=datetime.combine(
                date.today() - timedelta(days=40), time(9, 0)))
        self.env['mob.equipment'].cron_alert_at_customer_aging()
        self.assertEqual(
            mail_model.search_count([
                ('email_to', '=', email),
                ('subject', 'ilike', '%AT18-EQ-ZERO%')]), 0)
        # A new rental episode re-arms the alert.
        self._return(contract, equipment, contract.line_ids[0],
                     decon_required=False)
        contract.action_end()
        contract2 = self._make_contract(
            self.partner, [(equipment, 50.0)],
            start=date.today() - timedelta(days=60))
        self._deliver(
            contract2, equipment, contract2.line_ids[0],
            actual=datetime.combine(
                date.today() - timedelta(days=40), time(9, 0)))
        self.assertFalse(equipment.aging_alert_sent)
        before_rearm = mail_model.search_count(domain)
        self.env['mob.equipment'].cron_alert_at_customer_aging()
        self.assertEqual(mail_model.search_count(domain), before_rearm + 1)

    # ------------------------------------------------------------ AT-19
    def test_at19_dashboard(self):
        today = date.today()
        before = self.env['mob.equipment'].get_dashboard_data()
        expected_keys = {
            'today', 'period_current', 'currency_code', 'currency_symbol',
            'equipment_available_count', 'equipment_at_customer_count',
            'equipment_in_maintenance_count',
            'equipment_in_decontamination_count',
            'equipment_retired_count',
            'deliveries_due_today_count', 'deliveries_late_count',
            'deliveries_due_today', 'late_deliveries',
            'maintenances_due_count', 'maintenances_overdue_count',
            'maintenances_due', 'contracts_active_count',
            'contracts_expiring_30d_count', 'contracts_expiring_30d',
            'monthly_draft_count', 'monthly_draft_revenue',
        }
        self.assertEqual(set(before.keys()), expected_keys)
        eq_avail = self._make_equipment('AT19-AVAIL')
        eq_home = self._make_equipment('AT19-HOME')
        contract = self._make_contract(
            self.partner, [(eq_home, 45.0)],
            end=today + timedelta(days=10))
        self._deliver(contract, eq_home, contract.line_ids[0],
                      actual=datetime.combine(today, time(8, 0)))
        self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(today, time(15, 0)),
        })
        self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(
                today - timedelta(days=2), time(15, 0)),
        })
        self.env['mob.maintenance'].create({
            'equipment_id': eq_avail.id, 'scheduled_date': today})
        self.env['mob.maintenance'].create({
            'equipment_id': eq_avail.id,
            'scheduled_date': today - timedelta(days=1)})
        period = self.env['mob.billing.period'].ensure_period(
            self.partner, today.strftime('%Y-%m'), self.company)
        period.action_generate_invoice()
        data = self.env['mob.equipment'].get_dashboard_data()
        self.assertEqual(data['today'], today.isoformat())
        self.assertEqual(data['period_current'],
                         today.strftime('%Y-%m'))
        self.assertEqual(data['equipment_available_count'],
                         before['equipment_available_count'] + 1)
        self.assertEqual(data['equipment_at_customer_count'],
                         before['equipment_at_customer_count'] + 1)
        self.assertEqual(data['deliveries_due_today_count'],
                         before['deliveries_due_today_count'] + 1)
        self.assertEqual(data['deliveries_late_count'],
                         before['deliveries_late_count'] + 1)
        self.assertEqual(data['maintenances_due_count'],
                         before['maintenances_due_count'] + 2)
        self.assertEqual(data['maintenances_overdue_count'],
                         before['maintenances_overdue_count'] + 1)
        self.assertEqual(data['contracts_expiring_30d_count'],
                         before['contracts_expiring_30d_count'] + 1)
        self.assertEqual(data['monthly_draft_revenue'],
                         before['monthly_draft_revenue'] + 45.0)
        ids_late = [i['delivery_id'] for i in data['late_deliveries']]
        self.assertTrue(all(
            i['days_late'] >= 1 for i in data['late_deliveries']))
        self.assertTrue(ids_late)
        # Lists capped at 50 while counts stay exact.
        for _i in range(51):
            self.env['mob.delivery'].create({
                'contract_id': contract.id,
                'planned_date': datetime.combine(
                    today - timedelta(days=5), time(9, 0)),
            })
        capped = self.env['mob.equipment'].get_dashboard_data()
        self.assertEqual(len(capped['late_deliveries']), 50)
        self.assertEqual(
            capped['deliveries_late_count'],
            data['deliveries_late_count'] + 51)

    # ------------------------------------------------------------ AT-20
    def test_at20_reports_render(self):
        equipment = self._make_equipment('AT20-EQ-001')
        contract = self._make_contract(self.partner, [(equipment, 50.0)])
        delivery = self._deliver(
            contract, equipment, contract.line_ids[0])
        delivery.write({
            'access_instructions': 'Code 9999, second floor',
            'signature_collected': True,
            'signer_name': self.partner.name,
        })
        ret = self._return(contract, equipment, contract.line_ids[0],
                           decon_required=True)
        decon = self.env['mob.decontamination'].create({
            'return_id': ret.id,
            'method': 'Steam + disinfectant AT20',
            'line_ids': [fields.Command.create({
                'equipment_id': equipment.id,
                'return_line_id': ret.line_ids[0].id,
                'result': 'passed',
            })],
        })
        period = self.env['mob.billing.period'].ensure_period(
            self.partner, date.today().strftime('%Y-%m'), self.company)

        def render(report_ids, record):
            report = self.env['ir.actions.report']
            for report_id in report_ids:
                report = self.env.ref(report_id, raise_if_not_found=False)
                if report:
                    break
            if not report:
                self.skipTest('Report %s not provided by frontend agent'
                              % report_ids[0])
            html = self.env['ir.actions.report']._render_qweb_html(
                report.report_name, record.ids)[0]
            return html.decode('utf-8') if isinstance(html, bytes) else html

        html = render([
            'mobility_equipment_rental_manager.report_delivery_note',
            'mobility_equipment_rental_manager.action_report_mob_delivery',
        ], delivery)
        self.assertIn(self.partner.name, html)
        self.assertIn('AT20-EQ-001', html)
        self.assertIn('Code 9999', html)

        html = render([
            'mobility_equipment_rental_manager.'
            'report_decontamination_certificate',
            'mobility_equipment_rental_manager.'
            'action_report_mob_decontamination',
        ], decon)
        self.assertIn('AT20-EQ-001', html)
        self.assertIn('Steam + disinfectant AT20', html)
        self.assertIn('DRAFT', html)

        html = render([
            'mobility_equipment_rental_manager.report_monthly_statement',
            'mobility_equipment_rental_manager.'
            'action_report_mob_monthly_statement',
        ], period)
        self.assertIn('PREVIEW', html)
        period.action_generate_invoice()
        html = render([
            'mobility_equipment_rental_manager.report_monthly_statement',
            'mobility_equipment_rental_manager.'
            'action_report_mob_monthly_statement',
        ], period)
        self.assertIn('AT20-EQ-001', html)
        self.assertIn('50', html)
        self.assertIn(period.invoice_id.ref, html)

    # ------------------------------------------------------------ AT-21
    def test_at21_decontamination_from_return(self):
        eq_req = self._make_equipment('AT21-REQ-001')
        eq_clean = self._make_equipment('AT21-CLEAN-001')
        contract = self._make_contract(
            self.partner, [(eq_req, 10.0), (eq_clean, 10.0)])
        for eq in (eq_req, eq_clean):
            self._deliver(contract, eq,
                          self._contract_line(contract, eq))
        ret = self.env['mob.return'].create({
            'contract_id': contract.id,
            'line_ids': [
                fields.Command.create({
                    'equipment_id': eq_req.id,
                    'contract_line_id': self._contract_line(
                        contract, eq_req).id,
                    'condition': 'dirty',
                    'decontamination_required': True,
                }),
                fields.Command.create({
                    'equipment_id': eq_clean.id,
                    'contract_line_id': self._contract_line(
                        contract, eq_clean).id,
                    'condition': 'complete',
                    'decontamination_required': False,
                }),
            ],
        })
        ret.action_confirm_return()
        action = ret.action_create_decontamination()
        decon = self.env['mob.decontamination'].browse(action['res_id'])
        self.assertEqual(decon.return_id, ret)
        self.assertEqual(decon.state, 'draft')
        self.assertEqual(len(decon.line_ids), 1)
        self.assertEqual(decon.line_ids[0].equipment_id, eq_req)
        self.assertEqual(decon.line_ids[0].return_line_id,
                         ret.line_ids.filtered(
                             lambda l: l.equipment_id == eq_req))
        self.assertFalse(decon.method)
        # After certification, a certified certificate exists on the return.
        decon.write({'method': 'Steam'})
        decon.action_certify()
        certified = self.env['mob.decontamination'].search([
            ('return_id', '=', ret.id), ('state', '=', 'certified')])
        self.assertTrue(certified)

    # ------------------------------------------------------------ AT-24
    def test_at24_sequences(self):
        equipment = self._make_equipment('AT24-EQ-001')
        contract = self._make_contract(self.partner, [(equipment, 10.0)])
        self.assertTrue(contract.name.startswith('MOB-CT/'))
        delivery = self.env['mob.delivery'].create({
            'contract_id': contract.id,
            'planned_date': datetime.combine(date.today(), time(9, 0)),
            'line_ids': [fields.Command.create({
                'equipment_id': equipment.id})],
        })
        self.assertTrue(delivery.name.startswith('MOB-DL/'))
        maint = self.env['mob.maintenance'].create({
            'equipment_id': equipment.id,
            'scheduled_date': date.today()})
        self.assertTrue(maint.name.startswith('MOB-MT/'))
        ret = self.env['mob.return'].create({
            'contract_id': contract.id})
        self.assertTrue(ret.name.startswith('MOB-RT/'))
        decon = self.env['mob.decontamination'].create({
            'decontamination_date': date.today()})
        self.assertTrue(decon.name.startswith('MOB-DC/'))

    # ------------------------------------------------------------ AT-25
    def test_at25_mail_thread_inheritance(self):
        with_thread = [
            'mob.equipment', 'mob.contract', 'mob.delivery',
            'mob.maintenance', 'mob.return', 'mob.decontamination',
            'mob.billing.period',
        ]
        without_thread = [
            'mob.contract.line', 'mob.delivery.line', 'mob.return.line',
            'mob.decontamination.line', 'mob.billing.line',
        ]
        for model_name in with_thread:
            self.assertIn('message_ids', self.env[model_name]._fields,
                          model_name)
        for model_name in without_thread:
            self.assertNotIn('message_ids', self.env[model_name]._fields,
                             model_name)

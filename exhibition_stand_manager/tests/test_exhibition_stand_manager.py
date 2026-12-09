# -*- coding: utf-8 -*-
"""Acceptance tests AT-01 -> AT-38 (backend scope, spec §23).

AT-02 is a manual install/uninstall/reinstall procedure (QA).
AT-01/AT-30/AT-31 resolve the frontend-owned views/reports when they
are present and skip cleanly when they are not (parallel build).
AT-03 checks demo counters when demo data was loaded, skips otherwise.
AT-38 checks the .po files when the frontend/publishing step produced
them, skips otherwise.
"""
import base64
import json
from datetime import timedelta
from pathlib import Path

try:
    from psycopg2 import IntegrityError
except ImportError:  # pragma: no cover - psycopg (v3) stacks
    from psycopg import errors as _pg_errors

    IntegrityError = _pg_errors.IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged

Command = fields.Command

MODULE = 'exhibition_stand_manager'


@tagged("post_install", "-at_install")
class TestExhibitionStandManager(TransactionCase):

    _counter = 0

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.admin_user = cls.env.ref('base.user_admin')
        cls.partner = cls._make_partner("AT Client Exhibition")
        cls.organizer = cls._make_partner("AT Organisateur Exhibition")
        cls.service_product = cls.env["product.template"].create({
            "name": "AT Prestation Exhibition",
            "type": "service",
            "list_price": 450.0,
        }).product_variant_id
        cls._ensure_sales_journal_and_income_account()
        cls.technician = cls._make_user(
            "at_exhib_technician",
            cls.env.ref("%s.group_technician" % MODULE))
        manager_groups = [
            cls.env.ref("%s.group_manager" % MODULE)]
        for group_xmlid in ('account.group_account_invoice',
                            'account.group_account_manager'):
            invoice_group = cls.env.ref(
                group_xmlid, raise_if_not_found=False)
            if invoice_group:
                manager_groups.append(invoice_group)
        cls.manager_user = cls._make_user(
            "at_exhib_manager", manager_groups)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @classmethod
    def _unique(cls, prefix):
        cls._counter += 1
        return "%s-%04d" % (prefix, cls._counter)

    @classmethod
    def _fields_view_get(cls, model_name, view_type):
        """fields_view_get was removed in Odoo 18; use get_views."""
        records = cls.env[model_name]
        if hasattr(records, 'get_views'):
            return records.get_views([(False, view_type)])
        return records.fields_view_get(view_type=view_type)

    @classmethod
    def _make_partner(cls, name):
        return cls.env["res.partner"].create({
            "name": name,
            "customer_rank": 1,
            "email": "%s@example.com" % name.lower().replace(" ", "."),
        })

    @classmethod
    def _set_groups(cls, user, groups):
        """Union groups using whichever field this version exposes."""
        users_fields = cls.env["res.users"]._fields
        if "groups_id" in users_fields:
            field_name = "groups_id"
        elif "group_ids" in users_fields:
            field_name = "group_ids"
        else:  # pragma: no cover - unknown future rename
            raise AssertionError("No known groups field on res.users")
        if isinstance(groups, (list, tuple)):
            group_ids = [
                group_id for group in groups
                for group_id in (group.ids if hasattr(group, "ids")
                                 else [group])]
        else:
            group_ids = list(groups.ids)
        merged_ids = sorted(set(user[field_name].ids) | set(group_ids))
        user.write({field_name: [Command.set(merged_ids)]})

    @classmethod
    def _make_user(cls, login, groups, company=None):
        company = company or cls.company
        user = cls.env["res.users"].create({
            "name": login.replace("_", " ").title(),
            "login": "%s@example.com" % login,
            "company_id": company.id,
            "company_ids": [Command.set([company.id])],
        })
        cls._set_groups(user, groups)
        return user

    @classmethod
    def _ensure_sales_journal_and_income_account(cls):
        company = cls.company
        journal = cls.env["account.journal"].search([
            ("type", "=", "sale"),
            ("company_id", "=", company.id),
        ], limit=1)
        if not journal:
            cls.env["account.journal"].create({
                "name": "Exhibition Test Sales",
                "code": "EXHS",
                "type": "sale",
                "company_id": company.id,
            })
        accounts = cls.env["account.account"].search([
            ("company_ids", "=", company.id),
        ])

        def _is_income(account):
            if account._fields.get("internal_group") \
                    and account.internal_group == "income":
                return True
            account_type = getattr(account, "account_type", False) \
                or getattr(account, "type", False)
            return account_type in ('income', 'income_other', 'revenue')

        if not accounts.filtered(_is_income):
            vals = {
                "name": "Exhibition Test Income",
                "code": "999020",
                "company_ids": [(6, 0, [company.id])],
            }
            if "account_type" in cls.env["account.account"]._fields:
                vals["account_type"] = "income"
            else:
                vals["type"] = "income"
            cls.env["account.account"].create(vals)

    def _dt(self, days=0, hours=0):
        return fields.Datetime.now() + timedelta(days=days, hours=hours)

    def _assert_raises(self, exception_type, func):
        """Run func expecting exception_type, inside a savepoint so the
        partially written transaction can be rolled back cleanly."""
        with self.assertRaises(exception_type):
            with self.cr.savepoint():
                func()

    # -- record builders ----------------------------------------------
    def _make_stand(self, name=None, code=False, company=None,
                    partner=None, **vals):
        values = {
            "partner_id": (partner or self.partner).id,
            "name": name or self._unique("Stand AT"),
            "width_m": 6.0,
            "depth_m": 5.0,
            "height_m": 2.8,
        }
        if code:
            values["code"] = code
        if company:
            values["company_id"] = company.id
        values.update(vals)
        return self.env["exhibition.stand"].create(values)

    def _make_element(self, stand, name=None, quantity=1,
                      element_type="structure", condition="good",
                      sequence=10):
        return self.env["exhibition.stand.element"].create({
            "stand_id": stand.id,
            "name": name or self._unique("Élément AT"),
            "element_type": element_type,
            "quantity_required": quantity,
            "condition": condition,
            "sequence": sequence,
        })

    def _make_case(self, stand, code=False, label=None, sealed=False,
                   seal_number=False):
        values = {
            "stand_id": stand.id,
            "label": label or self._unique("Caisse AT"),
        }
        if code:
            values["case_code"] = code
        if sealed:
            values["is_sealed"] = True
            values["seal_number"] = seal_number or "SC-AT"
        return self.env["exhibition.packing.case"].create(values)

    def _make_packing_line(self, case, element, quantity=1):
        return self.env["exhibition.packing.line"].create({
            "case_id": case.id,
            "element_id": element.id,
            "quantity": quantity,
        })

    def _make_show(self, name=None, company=None, organizer=None,
                   mounting_start=None, mounting_end=None,
                   dismantling_start=None, dismantling_end=None,
                   start_date=None, end_date=None):
        base = self._dt(days=30)
        values = {
            "organizer_id": (organizer or self.organizer).id,
            "name": name or self._unique("Salon AT"),
            "venue_name": "Hall AT",
            "city": "Paris AT",
            "allocated_stand_number": "H-AT",
            "start_date": start_date
            or (base + timedelta(days=2)).date(),
            "end_date": end_date or (base + timedelta(days=5)).date(),
            "mounting_start": mounting_start or base,
            "mounting_end": mounting_end or base + timedelta(days=1),
            "dismantling_start": dismantling_start
            or base + timedelta(days=10),
            "dismantling_end": dismantling_end
            or base + timedelta(days=11),
        }
        if company:
            values["company_id"] = company.id
        return self.env["exhibition.show"].create(values)

    def _make_deployment(self, stand, show, cases=(), mounting_crew=True,
                         dismantling_crew=True, responsible=None,
                         state="draft"):
        values = {
            "company_id": stand.company_id.id,
            "stand_id": stand.id,
            "show_id": show.id,
            "responsible_user_id": (responsible or self.admin_user).id,
            "state": state,
        }
        if cases:
            values["case_ids"] = [Command.set(
                [case.id for case in cases])]
        if mounting_crew is True:
            values["mounting_crew_ids"] = [Command.set(
                [self.admin_user.id])]
        elif mounting_crew:
            values["mounting_crew_ids"] = [Command.set(
                mounting_crew.ids)]
        if dismantling_crew is True:
            values["dismantling_crew_ids"] = [Command.set(
                [self.admin_user.id])]
        elif dismantling_crew:
            values["dismantling_crew_ids"] = [Command.set(
                dismantling_crew.ids)]
        return self.env["exhibition.deployment"].create(values)

    def _make_service(self, deployment, quantity=1.0, price=100.0,
                      name=None):
        return self.env["exhibition.deployment.service.line"].create({
            "deployment_id": deployment.id,
            "product_id": self.service_product.id,
            "name": name or self._unique("Service AT"),
            "quantity": quantity,
            "price_unit": price,
        })

    def _make_complete_setup(self, element_quantity=1, packed_quantity=None,
                             element_name=None, mounting_crew=True,
                             dismantling_crew=True, show=None):
        stand = self._make_stand()
        element = self._make_element(
            stand, name=element_name or self._unique("Élément AT"),
            quantity=element_quantity)
        case = self._make_case(stand)
        line = self._make_packing_line(
            case, element,
            packed_quantity if packed_quantity is not None
            else element_quantity)
        show = show or self._make_show()
        deployment = self._make_deployment(
            stand, show, cases=[case],
            mounting_crew=mounting_crew,
            dismantling_crew=dismantling_crew)
        return {
            "stand": stand, "element": element, "case": case,
            "line": line, "show": show, "deployment": deployment,
        }

    def _check_mandatory_montage(self, deployment):
        mandatory = deployment.checklist_line_ids.filtered(
            lambda line: line.kind == 'montage' and line.is_mandatory)
        for line in mandatory:
            if not line.is_done:
                line.is_done = True

    def _sign_reception(self, deployment):
        deployment.write({
            "client_signed_by_name": "Client AT",
            "client_signed_by_user_id": self.admin_user.id,
        })
        deployment.action_sign_reception()

    _WORKFLOW_ORDER = [
        'draft', 'packed', 'in_transit_out', 'assembling', 'assembled',
        'live', 'dismantling', 'returned_check', 'closed',
    ]

    def _advance_to(self, deployment, target):
        """Walk the workflow buttons until deployment reaches target."""
        while deployment.state != target:
            state = deployment.state
            if state == 'draft':
                deployment.action_pack()
            elif state == 'packed':
                deployment.action_start_transit()
            elif state == 'in_transit_out':
                deployment.action_start_assembly()
            elif state == 'assembling':
                self._check_mandatory_montage(deployment)
                deployment.action_mark_assembled()
            elif state == 'assembled':
                if not deployment.client_signed_at:
                    self._sign_reception(deployment)
                deployment.action_start_live()
            elif state == 'live':
                deployment.action_start_dismantling()
            elif state == 'dismantling':
                deployment.action_returned_check()
            elif state == 'returned_check':
                deployment.action_close()
            else:  # pragma: no cover - closed/unknown
                break
        return deployment

    def _activities_of(self, deployment):
        return self.env["mail.activity"].search([
            ("res_model", "=", "exhibition.deployment"),
            ("res_id", "=", deployment.id),
        ])

    # ------------------------------------------------------------------
    # Installation / demo (AT-01, AT-03)
    # ------------------------------------------------------------------
    def test_at_01_installation_and_resolvable_actions(self):
        for model_name in (
                'exhibition.stand', 'exhibition.stand.element',
                'exhibition.packing.case', 'exhibition.packing.line',
                'exhibition.show', 'exhibition.deployment',
                'exhibition.deployment.checklist.line',
                'exhibition.deployment.damage.line',
                'exhibition.deployment.service.line'):
            self.assertEqual(self.env[model_name]._name, model_name)
        action_xmlids = [
            'action_exhibition_stand', 'action_exhibition_packing_case',
            'action_exhibition_show', 'action_exhibition_deployment',
            'action_exhibition_deployment_calendar_mounting',
            'action_exhibition_deployment_calendar_dismantling',
            'action_exhibition_dashboard',
        ]
        missing = []
        checked = 0
        for xmlid in action_xmlids:
            action = self.env.ref(
                "%s.%s" % (MODULE, xmlid), raise_if_not_found=False)
            if not action:
                missing.append(xmlid)
                continue
            checked += 1
            if action._name == 'ir.actions.act_window' \
                    and action.res_model and action.view_mode:
                for view_type in action.view_mode.split(','):
                    view_type = view_type.strip()
                    if view_type in ('list', 'form', 'kanban', 'search',
                                     'calendar'):
                        self._fields_view_get(
                            action.res_model, view_type)
        if missing:
            self.skipTest(
                "Frontend actions not loaded yet: %s" % ', '.join(missing))
        self.assertGreater(checked, 0)

    def test_at_03_demo_dashboard_counters(self):
        demo_stand = self.env["exhibition.stand"].search([
            ("code", "=", "DEMO-STAND-001"),
        ], limit=1)
        if not demo_stand:
            self.skipTest("Demo data not loaded on this database")
        main_company = self.env.ref('base.main_company')
        data = self.env["exhibition.deployment"].with_company(
            main_company).get_dashboard_data()
        self.assertEqual(data['stand_count_at_workshop'], 0)
        self.assertEqual(data['stand_count_in_transit'], 0)
        self.assertEqual(data['stand_count_at_show'], 1)
        self.assertEqual(data['stand_count_in_returned_check'], 1)
        self.assertEqual(data['open_damage_count'], 1)
        self.assertEqual(data['mounting_deadlines_next_7_days'], 1)
        by_state = data['deployments_by_state']
        self.assertEqual(by_state['draft'], 2)
        self.assertEqual(by_state['live'], 1)
        self.assertEqual(by_state['returned_check'], 1)
        for state_value, count in by_state.items():
            if state_value not in ('draft', 'live', 'returned_check'):
                self.assertEqual(count, 0, state_value)

    # ------------------------------------------------------------------
    # Models, sequences, constraints (AT-04 -> AT-08)
    # ------------------------------------------------------------------
    def test_at_04_stand_sequence_surface_and_states(self):
        stand = self._make_stand(width_m=6.0, depth_m=5.0)
        self.assertTrue(stand.code.startswith('ES'))
        self.assertEqual(len(stand.code), 6)
        self.assertEqual(stand.surface_sqm, 30.0)
        self.assertEqual(stand.stand_state, 'at_workshop')
        setup = self._make_complete_setup()
        setup['deployment'].action_generate_standard_checklists()
        dep = setup['deployment']
        dep.action_pack()
        self.assertEqual(setup['stand'].stand_state, 'at_workshop')
        dep.action_start_transit()
        self.assertEqual(setup['stand'].stand_state, 'in_transit')
        dep.action_start_assembly()
        self.assertEqual(setup['stand'].stand_state, 'at_show')
        self._advance_to(dep, 'returned_check')
        self.assertEqual(setup['stand'].stand_state, 'returned_check')
        dep.action_close()
        self.assertEqual(setup['stand'].stand_state, 'at_workshop')

    def test_at_05_nested_create_company_inheritance(self):
        stand = self.env["exhibition.stand"].create({
            "partner_id": self.partner.id,
            "name": self._unique("Stand imbriqué AT"),
            "code": self._unique("AT05"),
            "width_m": 4.0, "depth_m": 3.0, "height_m": 2.5,
            "element_ids": [Command.create({
                "name": "Élément imbriqué AT", "element_type": "counter",
                "quantity_required": 2, "sequence": 10,
            })],
            "case_ids": [Command.create({
                "case_code": self._unique("AT05-CASE"),
                "label": "Caisse imbriquée AT",
            })],
        })
        element = stand.element_ids
        case = stand.case_ids
        self.assertEqual(len(element), 1)
        self.assertEqual(len(case), 1)
        self.assertEqual(element.company_id, stand.company_id)
        self.assertEqual(case.company_id, stand.company_id)
        line = self._make_packing_line(case, element, quantity=2)
        self.assertEqual(line.company_id, stand.company_id)
        self.assertTrue(line.company_id)
        self.assertEqual(case.total_items, 2)
        self.assertEqual(element.packed_quantity, 2)

    def test_at_06_duplicates_raise_validation_error(self):
        stand = self._make_stand(code=self._unique("AT06"))
        self._assert_raises(ValidationError, lambda: self._make_stand(
            code=stand.code))
        case = self._make_case(stand, code=self._unique("AT06-CASE"))
        other_stand = self._make_stand()
        self._assert_raises(ValidationError, lambda: self._make_case(
            other_stand, code=case.case_code))
        element = self._make_element(stand)
        self._make_packing_line(case, element, quantity=1)
        self._assert_raises(ValidationError, lambda:
                            self._make_packing_line(case, element, 1))
        show = self._make_show()
        self._make_deployment(stand, show)
        self._assert_raises(ValidationError, lambda:
                            self._make_deployment(stand, show))

    def test_at_07_packing_line_cross_stand_and_zero_quantity(self):
        stand_a = self._make_stand()
        stand_b = self._make_stand()
        element_b = self._make_element(stand_b, name="Élément stand B AT")
        case_a = self._make_case(stand_a)
        self._assert_raises(ValidationError, lambda:
                            self._make_packing_line(case_a, element_b, 1))
        element_a = self._make_element(stand_a)
        self._assert_raises(ValidationError, lambda:
                            self._make_packing_line(case_a, element_a, 0))

    def test_at_08_date_and_value_constraints(self):
        self._assert_raises(ValidationError, lambda: self._make_show(
            start_date=self._dt(days=40).date(),
            end_date=self._dt(days=39).date()))
        base = self._dt(days=30)
        self._assert_raises(ValidationError, lambda: self._make_show(
            mounting_start=base + timedelta(days=1),
            mounting_end=base))
        self._assert_raises(ValidationError, lambda: self._make_show(
            mounting_end=base + timedelta(days=5),
            dismantling_start=base + timedelta(days=4)))
        self._assert_raises(ValidationError, lambda: self._make_stand(
            width_m=0.0))
        setup = self._make_complete_setup()
        dep = setup['deployment']
        self._assert_raises(ValidationError, lambda:
                            self.env["exhibition.deployment.damage.line"]
                            .create({
                                "deployment_id": dep.id,
                                "description": "Avarie négative AT",
                                "repair_cost": -10.0,
                            }))
        self._assert_raises(ValidationError, lambda:
                            self._make_service(dep, quantity=0.0))

    # ------------------------------------------------------------------
    # Workflow and gates (AT-09 -> AT-17)
    # ------------------------------------------------------------------
    def test_at_09_packing_gate(self):
        setup = self._make_complete_setup(
            element_quantity=2, packed_quantity=1,
            element_name="Comptoir AT-G1")
        dep = setup['deployment']
        with self.assertRaises(ValidationError) as ctx:
            dep.action_pack()
        self.assertIn("Comptoir AT-G1", str(ctx.exception))
        self.assertEqual(dep.state, 'draft')
        setup['line'].quantity = 2
        dep.action_pack()
        self.assertEqual(dep.state, 'packed')
        # No case selected.
        stand = self._make_stand()
        self._make_element(stand)
        show = self._make_show()
        dep_no_case = self._make_deployment(stand, show)
        self._assert_raises(ValidationError, dep_no_case.action_pack)
        # All elements retired.
        stand_r = self._make_stand()
        self._make_element(stand_r, condition='retired')
        case_r = self._make_case(stand_r)
        show_r = self._make_show()
        dep_r = self._make_deployment(stand_r, show_r, cases=[case_r])
        self._assert_raises(ValidationError, dep_r.action_pack)

    def test_at_10_case_exclusivity(self):
        setup = self._make_complete_setup()
        dep1 = setup['deployment']
        dep1.action_pack()
        show2 = self._make_show()
        dep2 = self._make_deployment(
            setup['stand'], show2, cases=[setup['case']])
        # dep2 still draft: does not disturb dep1 packed.
        self.assertEqual(dep1.state, 'packed')
        self._assert_raises(ValidationError, dep2.action_pack)
        dep1.action_back_to_draft()
        dep2.action_pack()
        self.assertEqual(dep2.state, 'packed')

    def test_at_11_sequence_and_direct_state_write(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        self._assert_raises(UserError, dep.action_start_transit)
        self._assert_raises(UserError, dep.action_start_live)
        self._assert_raises(ValidationError, lambda: dep.write(
            {'state': 'packed'}))
        # Writing the current value is not a transition and is allowed.
        dep.write({'state': 'draft'})
        self.assertEqual(dep.state, 'draft')

    def test_at_12_checklist_gate(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        self._advance_to(dep, 'assembling')
        mandatory = dep.checklist_line_ids.filtered(
            lambda line: line.kind == 'montage' and line.is_mandatory)
        self.assertTrue(mandatory)
        self._assert_raises(UserError, dep.action_mark_assembled)
        self.assertEqual(dep.state, 'assembling')
        # Optional steps stay unchecked: they must not block.
        optional = dep.checklist_line_ids.filtered(
            lambda line: line.kind == 'montage' and not line.is_mandatory)
        for line in mandatory:
            line.is_done = True
        dep.action_mark_assembled()
        self.assertEqual(dep.state, 'assembled')
        self.assertTrue(all(not line.is_done for line in optional))
        # No mandatory montage line at all.
        setup2 = self._make_complete_setup()
        dep2 = setup2['deployment']
        self.env["exhibition.deployment.checklist.line"].create({
            "deployment_id": dep2.id, "kind": 'dismantling',
            "name": "Étape démontage seule AT", "is_mandatory": True,
        })
        self._advance_to(dep2, 'assembling')
        self._assert_raises(UserError, dep2.action_mark_assembled)

    def test_at_13_signature_gate(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        self._advance_to(dep, 'assembled')
        self._assert_raises(UserError, dep.action_sign_reception)
        self._assert_raises(UserError, dep.action_start_live)
        self._sign_reception(dep)
        self.assertTrue(dep.client_signed_at)
        dep.action_start_live()
        self.assertEqual(dep.state, 'live')

    def test_at_14_full_happy_path(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        for expected in ('packed', 'in_transit_out', 'assembling',
                         'assembled', 'live', 'dismantling',
                         'returned_check', 'closed'):
            self._advance_to(dep, expected)
            self.assertEqual(dep.state, expected)
        # The dismantling checklist was never required to proceed.
        dismantling = dep.checklist_line_ids.filtered(
            lambda line: line.kind == 'dismantling')
        self.assertTrue(dismantling)
        self.assertTrue(all(not line.is_done for line in dismantling))

    def test_at_15_damage_gate_and_treatment_stamp(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        self._advance_to(dep, 'returned_check')
        damage = self.env["exhibition.deployment.damage.line"].create({
            "deployment_id": dep.id,
            "element_id": setup['element'].id,
            "description": "Rayure AT au retour",
            "repair_cost": 120.0,
        })
        self.assertTrue(dep.has_open_damage)
        self.assertEqual(dep.open_damage_count, 1)
        self._assert_raises(UserError, dep.action_close)
        self.assertEqual(dep.state, 'returned_check')
        damage.is_treated = True
        self.assertEqual(damage.treated_by_id, self.env.user)
        self.assertTrue(damage.treated_at)
        self.assertEqual(dep.open_damage_count, 0)
        self.assertEqual(dep.damage_total, 120.0)
        dep.action_close()
        self.assertEqual(dep.state, 'closed')

    def test_at_16_roles_close_and_invoice(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        self._advance_to(dep, 'returned_check')
        tech_dep = self.env(user=self.technician)[
            'exhibition.deployment'].browse(dep.id)
        with self.assertRaises(AccessError):
            tech_dep.action_close()
        with self.assertRaises(AccessError):
            tech_dep.action_create_invoice()
        manager_dep = self.env(user=self.manager_user)[
            'exhibition.deployment'].browse(dep.id)
        manager_dep.action_close()
        self.assertEqual(dep.state, 'closed')

    def test_at_17_crews_required(self):
        setup = self._make_complete_setup(mounting_crew=False)
        dep = setup['deployment']
        dep.action_pack()
        dep.action_start_transit()
        self._assert_raises(ValidationError, dep.action_start_assembly)
        dep.write({'mounting_crew_ids': [Command.set(
            [self.admin_user.id])]})
        dep.action_start_assembly()
        self.assertEqual(dep.state, 'assembling')
        self._assert_raises(ValidationError, lambda: dep.write(
            {'mounting_crew_ids': [Command.clear()]}))
        self.assertTrue(dep.mounting_crew_ids)
        # Dismantling crew.
        setup2 = self._make_complete_setup(mounting_crew=True,
                                           dismantling_crew=False)
        dep2 = setup2['deployment']
        dep2.action_generate_standard_checklists()
        self._advance_to(dep2, 'live')
        self._assert_raises(
            ValidationError, dep2.action_start_dismantling)
        dep2.write({'dismantling_crew_ids': [Command.set(
            [self.admin_user.id])]})
        dep2.action_start_dismantling()
        self.assertEqual(dep2.state, 'dismantling')
        self._assert_raises(ValidationError, lambda: dep2.write(
            {'dismantling_crew_ids': [Command.clear()]}))

    # ------------------------------------------------------------------
    # Billing (AT-18 -> AT-21)
    # ------------------------------------------------------------------
    def _setup_live_with_services(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        self._make_service(dep, quantity=2.0, price=450.0,
                           name="Montage AT facture")
        self._make_service(dep, quantity=1.0, price=350.0,
                           name="Transport AT facture")
        dep.action_generate_standard_checklists()
        self._advance_to(dep, 'live')
        return setup

    def test_at_18_invoice_creation_and_frozen_lines(self):
        setup = self._setup_live_with_services()
        dep = setup['deployment']
        manager_dep = self.env(user=self.manager_user)[
            'exhibition.deployment'].browse(dep.id)
        result = manager_dep.action_create_invoice()
        self.assertEqual(result.get('type'), 'ir.actions.act_window')
        self.assertEqual(result.get('res_model'), 'account.move')
        move = self.env['account.move'].browse(result['res_id'])
        self.assertEqual(move.move_type, 'out_invoice')
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.partner_id, setup['stand'].partner_id)
        self.assertNotEqual(move.partner_id, setup['show'].organizer_id)
        self.assertEqual(move.journal_id.type, 'sale')
        self.assertEqual(move.journal_id.company_id, dep.company_id)
        self.assertEqual(len(move.invoice_line_ids), 2)
        total = sum(line.price_total for line in move.invoice_line_ids)
        self.assertAlmostEqual(total, 900.0 + 350.0, places=2)
        for service_line in dep.service_line_ids:
            self.assertTrue(service_line.invoice_line_id)
            self.assertTrue(service_line.is_invoiced)
            self.assertEqual(service_line.invoice_id, move)
        billed = dep.service_line_ids[0]
        self._assert_raises(ValidationError, lambda: billed.write(
            {'quantity': 5.0}))
        self._assert_raises(ValidationError, lambda: billed.write(
            {'price_unit': 1.0}))
        self._assert_raises(ValidationError, billed.unlink)

    def test_at_19_invoice_idempotence(self):
        setup = self._setup_live_with_services()
        dep = setup['deployment']

        def _move_count():
            return self.env['account.move'].search_count([
                ('invoice_origin', '=', dep.display_name),
            ])

        before = _move_count()
        result = dep.action_create_invoice()
        self.assertEqual(result.get('res_model'), 'account.move')
        self.assertEqual(_move_count(), before + 1)
        second = dep.action_create_invoice()
        self.assertEqual(second.get('tag'), 'display_notification')
        self.assertEqual(second['params']['type'], 'warning')
        self.assertEqual(_move_count(), before + 1)
        new_line = self._make_service(dep, quantity=1.0, price=75.0,
                                      name="Extra AT facture")
        dep.action_create_invoice()
        self.assertEqual(_move_count(), before + 2)
        last_move = self.env['account.move'].search([
            ('invoice_origin', '=', dep.display_name),
        ], order='id desc', limit=1)
        self.assertEqual(len(last_move.invoice_line_ids), 1)
        self.assertEqual(last_move.invoice_line_ids.product_id,
                         new_line.product_id)
        self.assertAlmostEqual(
            last_move.invoice_line_ids[0].price_unit, 75.0, places=2)

    def test_at_20_invoice_state_guards(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        self._make_service(dep, price=50.0)
        self._assert_raises(UserError, dep.action_create_invoice)
        dep.action_generate_standard_checklists()
        self._advance_to(dep, 'assembling')
        self._assert_raises(UserError, dep.action_create_invoice)
        self._advance_to(dep, 'closed')
        self._make_service(dep, price=60.0, name="Réparation AT fermée")
        result = dep.action_create_invoice()
        self.assertEqual(result.get('res_model'), 'account.move')

    def test_at_21_technician_acl(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        tech_env = self.env(user=self.technician)
        self._assert_raises(AccessError, lambda:
                            tech_env['exhibition.deployment.service.line']
                            .create({
                                "deployment_id": dep.id,
                                "product_id": self.service_product.id,
                                "quantity": 1.0, "price_unit": 10.0,
                            }))
        tech_stand = tech_env['exhibition.stand'].browse(
            setup['stand'].id)
        self._assert_raises(AccessError, tech_stand.unlink)
        tech_dep = tech_env['exhibition.deployment'].browse(dep.id)
        self._assert_raises(AccessError, tech_dep.unlink)

    # ------------------------------------------------------------------
    # Multi-company (AT-22, AT-23)
    # ------------------------------------------------------------------
    def _make_company(self, name):
        return self.env["res.company"].create({"name": name})

    def test_at_22_company_isolation_and_shared_case_code(self):
        company_b = self._make_company("AT Company B")
        user_b = self._make_user(
            "at_exhib_b", self.env.ref("%s.group_technician" % MODULE),
            company=company_b)
        stand_a = self._make_stand()
        case_a = self._make_case(stand_a, code="AT22-SHARED")
        env_b = self.env(user=user_b)
        self.assertFalse(env_b['exhibition.stand'].search([
            ('id', '=', stand_a.id)]))
        # On Odoo 19+ a plain internal user cannot create partners;
        # create it as admin bound to company B instead.
        partner_b = self.env['res.partner'].create({
            "name": "Client AT B", "customer_rank": 1,
            "company_id": company_b.id})
        stand_b = env_b['exhibition.stand'].create({
            "partner_id": partner_b.id,
            "name": "Stand AT B",
            "code": self._unique("AT22B"),
            "width_m": 3.0, "depth_m": 3.0, "height_m": 2.5,
        })
        self.assertEqual(stand_b.company_id, company_b)
        element_b = env_b['exhibition.stand.element'].create({
            "stand_id": stand_b.id, "name": "Élément AT B",
            "element_type": "structure", "quantity_required": 1,
        })
        case_b = env_b['exhibition.packing.case'].create({
            "stand_id": stand_b.id, "case_code": "AT22-SHARED",
            "label": "Caisse AT B",
        })
        self.assertEqual(case_b.case_code, case_a.case_code)
        line_b = env_b['exhibition.packing.line'].create({
            "case_id": case_b.id, "element_id": element_b.id,
            "quantity": 1,
        })
        self.assertEqual(line_b.company_id, company_b)
        self.assertEqual(element_b.company_id, company_b)
        self.assertEqual(case_b.company_id, company_b)

    def test_at_23_cross_company_coherence(self):
        company_b = self._make_company("AT Company C")
        stand_a = self._make_stand()
        show_b = self._make_show(company=company_b)
        self._assert_raises(ValidationError, lambda:
                            self._make_deployment(stand_a, show_b))
        partner_b = self._make_partner("AT Client Cross")
        stand_b = self._make_stand(
            company=company_b, partner=partner_b)
        case_b = self._make_case(stand_b)
        show_a = self._make_show()
        self._assert_raises(ValidationError, lambda:
                            self._make_deployment(
                                stand_a, show_a, cases=[case_b]))

    # ------------------------------------------------------------------
    # Dashboard, searches, crons (AT-24 -> AT-29)
    # ------------------------------------------------------------------
    def test_at_24_dashboard_contract(self):
        company = self._make_company("AT Dashboard Co")
        stand_workshop = self._make_stand(company=company)
        show_soon = self._make_show(
            company=company, mounting_start=self._dt(days=6),
            mounting_end=self._dt(days=7),
            dismantling_start=self._dt(days=12),
            dismantling_end=self._dt(days=13),
            start_date=self._dt(days=8).date(),
            end_date=self._dt(days=10).date())
        self._make_deployment(stand_workshop, show_soon)
        stand_b = self._make_stand(company=company)
        self._make_element(stand_b)
        show_past = self._make_show(
            company=company, mounting_start=self._dt(days=-5),
            mounting_end=self._dt(days=-4),
            dismantling_start=self._dt(days=2),
            dismantling_end=self._dt(days=3),
            start_date=self._dt(days=-3).date(),
            end_date=self._dt(days=-1).date())
        dep_live = self._make_deployment(
            stand_b, show_past, state='live')
        self.env["exhibition.deployment.damage.line"].create({
            "deployment_id": dep_live.id,
            "description": "Avarie dashboard AT",
            "repair_cost": 10.0,
        })
        data = self.env["exhibition.deployment"].with_company(
            company).get_dashboard_data()
        self.assertEqual(set(data.keys()), {
            'company_id', 'company_name', 'generated_at',
            'stand_count_at_workshop', 'stand_count_in_transit',
            'stand_count_at_show', 'stand_count_in_returned_check',
            'open_damage_count', 'mounting_deadlines_next_7_days',
            'deployments_by_state', 'upcoming_mounting_windows',
            'active_deployments',
        })
        self.assertEqual(len(data['deployments_by_state']), 9)
        self.assertEqual(data['stand_count_at_workshop'], 1)
        self.assertEqual(data['stand_count_in_transit'], 0)
        self.assertEqual(data['stand_count_at_show'], 1)
        self.assertEqual(data['stand_count_in_returned_check'], 0)
        self.assertEqual(data['open_damage_count'], 1)
        self.assertEqual(data['mounting_deadlines_next_7_days'], 1)
        self.assertEqual(data['deployments_by_state']['draft'], 1)
        self.assertEqual(data['deployments_by_state']['live'], 1)
        json.dumps(data)
        upcoming = data['upcoming_mounting_windows']
        self.assertTrue(upcoming)
        self.assertLessEqual(len(upcoming), 20)
        starts = [item['mounting_start'] for item in upcoming]
        self.assertEqual(starts, sorted(starts))
        actives = data['active_deployments']
        active_starts = [item['mounting_start'] for item in actives]
        self.assertEqual(active_starts, sorted(active_starts))
        for item in actives:
            self.assertIn('packing_is_complete', item)
            self.assertIn('open_damage_count', item)

    def test_at_25_cron_mounting_j7_j2(self):
        stand = self._make_stand()
        show_j7 = self._make_show(
            mounting_start=self._dt(days=6),
            mounting_end=self._dt(days=7),
            dismantling_start=self._dt(days=12),
            dismantling_end=self._dt(days=13),
            start_date=self._dt(days=8).date(),
            end_date=self._dt(days=10).date())
        dep = self._make_deployment(
            stand, show_j7, responsible=self.technician)
        model = self.env['exhibition.deployment']
        model._cron_alert_mounting_windows()
        acts = self._activities_of(dep).filtered(
            lambda act: act.summary and act.summary.startswith('[J-7]'))
        self.assertEqual(len(acts), 1)
        self.assertEqual(acts.user_id, self.technician)
        model._cron_alert_mounting_windows()
        acts = self._activities_of(dep).filtered(
            lambda act: act.summary and act.summary.startswith('[J-7]'))
        self.assertEqual(len(acts), 1)
        # J-2 fixture: most urgent marker only.
        stand2 = self._make_stand()
        show_j2 = self._make_show(
            mounting_start=self._dt(days=1),
            mounting_end=self._dt(days=2),
            dismantling_start=self._dt(days=7),
            dismantling_end=self._dt(days=8),
            start_date=self._dt(days=3).date(),
            end_date=self._dt(days=5).date())
        dep2 = self._make_deployment(stand2, show_j2)
        model._cron_alert_mounting_windows()
        acts2 = self._activities_of(dep2)
        self.assertEqual(len(acts2.filtered(
            lambda act: act.summary.startswith('[J-2]'))), 1)
        self.assertFalse(acts2.filtered(
            lambda act: act.summary.startswith('[J-7]')))

    def test_at_26_cron_mounting_window_overdue(self):
        show = self._make_show(
            mounting_start=self._dt(days=-2),
            mounting_end=self._dt(hours=-1),
            dismantling_start=self._dt(days=3),
            dismantling_end=self._dt(days=4),
            start_date=self._dt(days=-1).date(),
            end_date=self._dt(days=1).date())
        setup = self._make_complete_setup(show=show)
        dep = setup['deployment']
        dep.action_pack()
        model = self.env['exhibition.deployment']
        model._cron_alert_mounting_windows()
        acts = self._activities_of(dep).filtered(
            lambda act: act.summary
            and act.summary.startswith('[Fenêtre dépassée]'))
        self.assertEqual(len(acts), 1)
        model._cron_alert_mounting_windows()
        acts = self._activities_of(dep).filtered(
            lambda act: act.summary
            and act.summary.startswith('[Fenêtre dépassée]'))
        self.assertEqual(len(acts), 1)

    def test_at_27_cron_unreturned_cases(self):
        show = self._make_show(
            mounting_start=self._dt(days=-10),
            mounting_end=self._dt(days=-9),
            dismantling_start=self._dt(days=-3),
            dismantling_end=self._dt(hours=-49),
            start_date=self._dt(days=-8).date(),
            end_date=self._dt(days=-6).date())
        setup = self._make_complete_setup(show=show)
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        self._advance_to(dep, 'live')
        model = self.env['exhibition.deployment']
        model._cron_alert_unreturned_cases()
        acts = self._activities_of(dep).filtered(
            lambda act: act.summary
            and act.summary.startswith('[Caisse non restituée]'))
        self.assertEqual(len(acts), 1)
        model._cron_alert_unreturned_cases()
        acts = self._activities_of(dep).filtered(
            lambda act: act.summary
            and act.summary.startswith('[Caisse non restituée]'))
        self.assertEqual(len(acts), 1)
        # Same fixture in returned_check: cases are back, no alert.
        self._advance_to(dep, 'returned_check')
        before = len(self._activities_of(dep).filtered(
            lambda act: act.summary
            and act.summary.startswith('[Caisse non restituée]')))
        model._cron_alert_unreturned_cases()
        after = self._activities_of(dep).filtered(
            lambda act: act.summary
            and act.summary.startswith('[Caisse non restituée]'))
        self.assertEqual(len(after), before)

    def test_at_28_cron_sync_states(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        self._advance_to(dep, 'live')
        stand_before = setup['stand'].stand_state
        case_before = setup['case'].case_state
        activities_before = len(self._activities_of(dep))
        self.env['exhibition.deployment']. \
            _cron_sync_stand_and_case_states()
        self.assertEqual(setup['stand'].stand_state, stand_before)
        self.assertEqual(setup['case'].case_state, case_before)
        self.assertEqual(len(self._activities_of(dep)),
                         activities_before)

    def test_at_29_compute_searches(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        stand = setup['stand']
        found = self.env['exhibition.stand'].search([
            ('stand_state', '=', 'at_workshop')])
        self.assertIn(stand, found)
        self.env["exhibition.deployment.damage.line"].create({
            "deployment_id": dep.id,
            "description": "Avarie recherche AT",
            "repair_cost": 5.0,
        })
        found_dep = self.env['exhibition.deployment'].search([
            ('has_open_damage', '=', True)])
        self.assertIn(dep, found_dep)
        # Overdue search: '=' True, 'in' [True], and the False complement.
        show_overdue = self._make_show(
            mounting_start=self._dt(days=-3),
            mounting_end=self._dt(days=-1),
            dismantling_start=self._dt(days=2),
            dismantling_end=self._dt(days=3),
            start_date=self._dt(days=-1).date(),
            end_date=self._dt(days=1).date())
        dep_overdue = self._make_deployment(stand, show_overdue)
        for domain in ([('is_mounting_overdue', '=', True)],
                       [('is_mounting_overdue', 'in', [True])]):
            found_overdue = self.env['exhibition.deployment'].search(domain)
            self.assertIn(dep_overdue, found_overdue)
        found_not_overdue = self.env['exhibition.deployment'].search([
            ('is_mounting_overdue', '=', False)])
        self.assertNotIn(dep_overdue, found_not_overdue)
        self.assertIn(dep, found_not_overdue)
        # Show mounting window status through its search=, 3 values.
        show_upcoming = self._make_show()
        show_open = self._make_show(
            mounting_start=self._dt(days=-1),
            mounting_end=self._dt(days=1),
            dismantling_start=self._dt(days=5),
            dismantling_end=self._dt(days=6),
            start_date=self._dt(days=-1).date(),
            end_date=self._dt(days=2).date())
        show_passed = self._make_show(
            mounting_start=self._dt(days=-5),
            mounting_end=self._dt(days=-3),
            dismantling_start=self._dt(days=1),
            dismantling_end=self._dt(days=2),
            start_date=self._dt(days=-2).date(),
            end_date=self._dt(days=-1).date())
        for value, expected_show in (
                ('upcoming', show_upcoming),
                ('open_now', show_open),
                ('passed', show_passed)):
            found_shows = self.env['exhibition.show'].search([
                ('mounting_window_status', '=', value)])
            self.assertIn(expected_show, found_shows, value)
            found_in = self.env['exhibition.show'].search([
                ('mounting_window_status', 'in', [value])])
            self.assertIn(expected_show, found_in, value)

    # ------------------------------------------------------------------
    # Reports, views, misc (AT-30 -> AT-38)
    # ------------------------------------------------------------------
    def test_at_30_reports_rendering(self):
        reports = self.env['ir.actions.report'].search([
            ('model', '=', 'exhibition.deployment'),
            ('report_name', 'ilike', 'exhibition'),
        ])
        if not reports:
            self.skipTest("Frontend reports not loaded yet")
        setup = self._setup_live_with_services()
        dep = setup['deployment']
        setup['case'].write({
            'is_sealed': True, 'seal_number': 'AT30-SEAL-1'})
        self.env["exhibition.deployment.damage.line"].create({
            "deployment_id": dep.id,
            "element_id": setup['element'].id,
            "description": "Écrasement AT30 du visuel",
            "repair_cost": 80.0,
        })
        html_by_report = {}
        for report in reports:
            result = report._render_qweb_html(
                report.report_name, [dep.id])
            html = result[0] if isinstance(result, tuple) else result
            if isinstance(html, bytes):
                html = html.decode('utf-8', 'replace')
            html_by_report[report.report_name] = html
            self.assertIn(setup['show'].name, html, report.report_name)
        packing_html = ''
        receipt_html = ''
        return_html = ''
        for report_name, html in html_by_report.items():
            if report_name.endswith('packing_list'):
                packing_html = html
            elif report_name.endswith('assembly_receipt'):
                receipt_html = html
            elif report_name.endswith('return_slip'):
                return_html = html
        if packing_html:
            self.assertIn(setup['case'].case_code, packing_html)
            self.assertIn('AT30-SEAL-1', packing_html)
        if receipt_html:
            self.assertIn("Client AT", receipt_html)
        if return_html:
            self.assertIn("Écrasement AT30", return_html)
        # PDF rendering stays available and non-empty when supported.
        report = reports[0]
        render_pdf = getattr(report, '_render_qweb_pdf', None)
        if render_pdf:
            try:
                pdf = render_pdf(report.report_name, [dep.id])
            except TypeError:
                self.skipTest("PDF render signature differs on this "
                              "version; HTML rendering already checked")
            if isinstance(pdf, tuple):
                pdf = pdf[0]
            if not pdf or pdf[:4] != b'%PDF':
                self.skipTest(
                    "PDF binary renderer unavailable in this "
                    "environment; HTML rendering verified above")

    def test_at_31_views_and_stored_related_dates(self):
        action_xmlids = [
            'action_exhibition_stand', 'action_exhibition_packing_case',
            'action_exhibition_show', 'action_exhibition_deployment',
            'action_exhibition_deployment_calendar_mounting',
            'action_exhibition_deployment_calendar_dismantling',
        ]
        rendered = 0
        for xmlid in action_xmlids:
            action = self.env.ref(
                "%s.%s" % (MODULE, xmlid), raise_if_not_found=False)
            if not action or action._name != 'ir.actions.act_window':
                continue
            for view_type in (action.view_mode or '').split(','):
                view_type = view_type.strip()
                if view_type in ('list', 'form', 'kanban', 'search',
                                 'calendar'):
                    self._fields_view_get(
                        action.res_model, view_type)
                    rendered += 1
        if not rendered:
            self.skipTest("Frontend views not loaded yet")
        setup = self._make_complete_setup()
        dep = setup['deployment']
        self.assertEqual(dep.mounting_start,
                         setup['show'].mounting_start)
        self.assertEqual(dep.mounting_end, setup['show'].mounting_end)
        self.assertEqual(dep.dismantling_start,
                         setup['show'].dismantling_start)
        self.assertEqual(dep.dismantling_end,
                         setup['show'].dismantling_end)

    def test_at_32_guarded_deletions(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_pack()
        self._assert_raises(ValidationError, dep.unlink)
        self._assert_raises(ValidationError, setup['show'].unlink)
        self._assert_raises(ValidationError, setup['stand'].unlink)
        self._assert_raises(ValidationError, setup['case'].unlink)
        # A draft deployment can be deleted.
        setup2 = self._make_complete_setup()
        draft_dep = setup2['deployment']
        draft_dep.unlink()
        self.assertFalse(draft_dep.exists())

    def test_at_33_server_timestamps(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        line = self.env["exhibition.deployment.checklist.line"].create({
            "deployment_id": dep.id, "kind": 'montage',
            "name": "Étape horodatage AT", "is_mandatory": True,
            "sequence": 10,
        })
        line.is_done = True
        self.assertEqual(line.completed_by_id, self.env.user)
        self.assertTrue(line.completed_at)
        line.is_done = False
        self.assertFalse(line.completed_by_id)
        self.assertFalse(line.completed_at)
        damage = self.env["exhibition.deployment.damage.line"].create({
            "deployment_id": dep.id, "description": "Avarie horodatage AT",
            "repair_cost": 1.0,
        })
        damage.is_treated = True
        self.assertEqual(damage.treated_by_id, self.env.user)
        self.assertTrue(damage.treated_at)
        damage.is_treated = False
        self.assertFalse(damage.treated_by_id)
        self.assertFalse(damage.treated_at)
        case = setup['case']
        case.write({'seal_number': 'AT33-SEAL'})
        case.action_seal()
        self.assertTrue(case.is_sealed)
        self.assertTrue(case.sealed_at)
        case.action_unseal()
        self.assertFalse(case.is_sealed)
        self.assertFalse(case.sealed_at)
        self.assertEqual(case.seal_number, 'AT33-SEAL')

    def test_at_34_standard_checklists_generation(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_generate_standard_checklists()
        montage = dep.checklist_line_ids.filtered(
            lambda line: line.kind == 'montage')
        dismantling = dep.checklist_line_ids.filtered(
            lambda line: line.kind == 'dismantling')
        self.assertEqual(len(montage), 5)
        self.assertEqual(len(montage.filtered(
            lambda line: line.is_mandatory)), 4)
        self.assertEqual(len(dismantling), 4)
        dep.action_generate_standard_checklists()
        self.assertEqual(len(dep.checklist_line_ids), 9)

    def test_at_35_sealed_case_content_locked_in_transit(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        dep.action_pack()
        self._assert_raises(ValidationError, lambda:
                            setup['line'].write({'quantity': 5}))
        self._assert_raises(
            ValidationError, setup['case'].action_unseal)
        dep.action_back_to_draft()
        setup['line'].quantity = 5
        self.assertEqual(setup['line'].quantity, 5)

    def test_at_36_damage_photo_attachment(self):
        setup = self._make_complete_setup()
        dep = setup['deployment']
        damage = self.env["exhibition.deployment.damage.line"].create({
            "deployment_id": dep.id,
            "description": "Avarie photo AT",
            "repair_cost": 10.0,
        })
        attachment_model = self.env['ir.attachment']
        vals = {
            "name": "photo-at.txt",
            "res_model": "exhibition.deployment.damage.line",
            "res_id": damage.id,
        }
        if 'raw' in attachment_model._fields:
            vals['raw'] = b'photo-at36'
        else:
            vals['datas'] = base64.b64encode(b'photo-at36').decode('ascii')
        attachment = attachment_model.create(vals)
        damage.write({'attachment_ids': [Command.set([attachment.id])]})
        self.assertIn(attachment, damage.attachment_ids)

    def test_at_37_no_config_parameters(self):
        params = self.env['ir.config_parameter'].search([
            ('key', '=like', 'exhibition_%')])
        self.assertFalse(params)

    def test_at_38_translation_files_present(self):
        i18n_dir = Path(__file__).resolve().parent.parent / 'i18n'
        po_files = list(i18n_dir.glob('*.po')) if i18n_dir.exists() else []
        if not po_files:
            self.skipTest(
                "i18n .po files are produced by the frontend/publishing "
                "step, not by the backend build")
        names = {path.name for path in po_files}
        self.assertIn('fr.po', names)

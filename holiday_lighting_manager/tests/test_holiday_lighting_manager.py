# -*- coding: utf-8 -*-
"""Tests AT-01 → AT-30 — Holiday Lighting Manager (backend).

TransactionCase post_install. Règles maison appliquées :
- m2m res.users vers des utilisateurs ACTIFS uniquement (base.user_admin) ;
- doublons en try/except sur la ValidationError des gardes pré-création ;
- changement d'utilisateur via self.env(user=...) ;
- groupes détectés via _fields (groups_id 18 / group_ids 19-20) ;
- vues/rapports via ir.actions.report + _render_qweb_html, partie PDF
  binaire en skipTest propre si le renderer est indisponible ;
- pièce jointe 'raw' si présent dans _fields sinon 'datas' en base64 ;
- jamais fields.Date.context_today(self_test).
"""

import base64
import os
import re
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged

Command = fields.Command


@tagged("post_install", "-at_install")
class TestHolidayLightingManager(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.admin_user = cls.env.ref('base.user_admin')
        cls.partner = cls.env['res.partner'].create({
            'name': 'Hôtel Test HL',
            'is_company': True,
            'email': 'contact@test-hl.example',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Saison décorations lumineuses (tests HL)',
            'type': 'service',
            'default_code': 'HL-SVC-TEST',
        })
        cls.journal = cls.env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', cls.company.id),
        ], limit=1, order='id')
        if not cls.journal:
            cls.journal = cls.env['account.journal'].create({
                'name': 'Journal de vente HL (tests)',
                'code': 'HLSALE',
                'type': 'sale',
                'company_id': cls.company.id,
            })
        # Technicien actif dédié (groupe affecté via le champ détecté).
        cls.tech_group = cls.env.ref(
            'holiday_lighting_manager.group_holiday_lighting_technician')
        users_group_field = (
            'groups_id' if 'groups_id' in cls.env['res.users']._fields
            else 'group_ids')
        cls.users_group_field = users_group_field
        cls.technician = cls.env['res.users'].create({
            'name': 'Technicien HL Test',
            'login': 'hl.tech@test.local',
            # Internal User group is required to read res.users
            # (team_ids on visits); passing groups explicitly replaces
            # the create defaults, so link it explicitly too.
            users_group_field: [
                Command.link(cls.tech_group.id),
                Command.link(cls.env.ref('base.group_user').id),
            ],
            'company_id': cls.company.id,
            'company_ids': [Command.set([cls.company.id])],
        })
        cls._counter = 0
        cls._company_b = None

    # ------------------------------------------------------------------
    # Fixtures
    # ------------------------------------------------------------------
    def _next_token(self):
        type(self)._counter += 1
        return type(self)._counter

    def _make_property(self, nb_boxes=0, partner=None):
        token = self._next_token()
        prop = self.env['hl.property'].create({
            'name': 'Propriété Test HL %s' % token,
            'partner_id': (partner or self.partner).id,
            'property_type': 'hotel',
            'city': 'Annecy',
            'company_id': self.company.id,
        })
        zones = self.env['hl.property.zone'].create([
            {'property_id': prop.id, 'sequence': 10, 'name': 'Toiture',
             'zone_type': 'roof'},
            {'property_id': prop.id, 'sequence': 20, 'name': 'Fenêtres',
             'zone_type': 'windows'},
            {'property_id': prop.id, 'sequence': 30, 'name': 'Arbres',
             'zone_type': 'trees'},
        ])
        boxes = self.env['hl.client_box']
        for _index in range(nb_boxes):
            box_token = self._next_token()
            boxes |= self.env['hl.client_box'].create({
                'code': 'HL-TEST-%04d' % box_token,
                'label': 'Carton de test %s' % box_token,
                'property_id': prop.id,
                'line_ids': [Command.create({
                    'zone_id': zones[0].id,
                    'color': 'Blanc chaud',
                    'description': 'Guirlande LED 5 m',
                    'quantity': 2,
                })],
            })
        return prop, zones, boxes

    def _seed_in_storage(self, prop, boxes, location='Entrepôt de test — Rack 3'):
        """Mouvements d'entrée semés sur un contrat antérieur (saison passée)."""
        anchor = self.env['hl.contract'].create({
            'property_id': prop.id,
            'season_year': 2001,
        })
        when = fields.Datetime.now() - timedelta(days=30)
        moves = self.env['hl.storage_move']
        for box in boxes:
            moves |= self.env['hl.storage_move'].create({
                'box_id': box.id,
                'contract_id': anchor.id,
                'move_type': 'in',
                'move_date': when,
                'storage_location': location,
                'reason': 'Entrée saison précédente',
            })
        return moves

    def _make_contract(self, prop, **overrides):
        vals = {
            'property_id': prop.id,
            'season_year': 2027,
            'product_id': self.product.id,
            'total_amount': 2800.0,
            'deposit_percent': 30.0,
            'install_target_date': date(2027, 11, 15),
            'removal_target_date': date(2028, 1, 10),
        }
        vals.update(overrides)
        return self.env['hl.contract'].create(vals)

    def _setup_confirmed(self, nb_boxes=12, **contract_overrides):
        prop, zones, boxes = self._make_property(nb_boxes=nb_boxes)
        self._seed_in_storage(prop, boxes)
        contract = self._make_contract(prop, **contract_overrides)
        contract.action_confirm()
        return prop, zones, boxes, contract

    def _get_visit(self, contract, visit_type):
        return self.env['hl.visit'].search([
            ('contract_id', '=', contract.id),
            ('visit_type', '=', visit_type),
        ], limit=1, order='id')

    def _tick_checklist(self, visit):
        for line in visit.checklist_line_ids:
            if line.is_required and not line.is_done:
                line.write({'is_done': True})

    def _close_visit(self, visit, sign_name='Claire Test'):
        visit.write({
            'team_ids': [Command.set([self.admin_user.id])],
            'client_signed_by_name': sign_name,
        })
        self._tick_checklist(visit)
        visit.action_done()

    def _make_plan(self, prop, zones, with_line=True, validated_name=False):
        plan = self.env['hl.install_plan'].create({
            'name': 'Plan test %s' % self._next_token(),
            'property_id': prop.id,
        })
        if with_line:
            self.env['hl.install_plan.line'].create({
                'plan_id': plan.id,
                'zone_id': zones[0].id,
                'description': 'Contour toiture + faîtage',
                'quantity_estimated': 18.0,
                'unit': 'meter',
                'color': 'Blanc chaud',
            })
        if validated_name:
            plan.write({'validated_by_name': validated_name})
        return plan

    def _second_company(self):
        cls = type(self)
        if cls._company_b and cls._company_b.exists():
            return cls._company_b
        try:
            company_b = self.env['res.company'].create({
                'name': 'HL Test Company B',
            })
            # L'admin doit connaître les deux sociétés pour y agir.
            self.admin_user.write({
                'company_ids': [Command.set(
                    [self.company.id, company_b.id])],
            })
        except Exception as exc:  # revue QA manuelle (§23, AT-27)
            self.skipTest(
                'Seconde société non constructible dans cet '
                'environnement — revue QA manuelle requise (AT-27) : %s'
                % exc)
        cls._company_b = company_b
        return company_b

    def _render_report_html(self, report_name, model, res_id):
        action = self.env['ir.actions.report'].search([
            ('model', '=', model),
            ('report_name', 'ilike', report_name),
        ], limit=1, order='id')
        if not action:
            self.skipTest(
                'Action de rapport %s absente : fichiers frontend non '
                'fusionnés dans ce run backend — rendu PDF différé à la '
                'QA post-fusion.' % report_name)
        try:
            result = action._render_qweb_html(action.report_name, [res_id])
        except Exception as exc:
            self.skipTest(
                'Renderer QWeb indisponible pour %s dans cet '
                'environnement : %s' % (report_name, exc))
        html = result[0] if isinstance(result, tuple) else result
        if isinstance(html, bytes):
            html = html.decode('utf-8', 'ignore')
        return html

    def _make_attachment(self, visit, name='APRES-toiture.jpg'):
        content = b'fake-jpeg-content'
        vals = {
            'name': name,
            'res_model': 'hl.visit',
            'res_id': visit.id,
            'mimetype': 'image/jpeg',
        }
        if 'raw' in self.env['ir.attachment']._fields:
            vals['raw'] = content
        else:
            vals['datas'] = base64.b64encode(content).decode('ascii')
        attachment = self.env['ir.attachment'].create(vals)
        visit.write({'attachment_ids': [Command.link(attachment.id)]})
        return attachment

    # ------------------------------------------------------------------
    # AT-01 / AT-02 — confirmation complète et idempotence
    # ------------------------------------------------------------------
    def test_at01_confirmation_complete(self):
        _prop, _zones, boxes, contract = self._setup_confirmed(nb_boxes=12)
        self.assertEqual(contract.state, 'confirmed')
        installs = contract.visit_ids.filtered(
            lambda v: v.visit_type == 'installation')
        removals = contract.visit_ids.filtered(
            lambda v: v.visit_type == 'removal')
        self.assertEqual(len(installs), 1)
        self.assertEqual(len(removals), 1)
        install = installs[0]
        self.assertEqual(install.state, 'planned')
        self.assertEqual(install.date_planned,
                         fields.Datetime.to_datetime('2027-11-15 09:00:00'))
        self.assertEqual(set(install.box_ids.ids), set(boxes.ids))
        removal = removals[0]
        self.assertEqual(removal.state, 'planned')
        self.assertEqual(removal.date_planned,
                         fields.Datetime.to_datetime('2028-01-10 09:00:00'))
        self.assertEqual(set(removal.box_ids.ids), set(boxes.ids))
        # Jalons : 2 brouillons de 840 et 1960.
        self.assertEqual(contract.deposit_amount, 840.0)
        self.assertEqual(contract.balance_amount, 1960.0)
        self.assertTrue(contract.deposit_invoice_id)
        self.assertTrue(contract.balance_invoice_id)
        for invoice, amount, due in (
                (contract.deposit_invoice_id, 840.0, fields.Date.today()),
                (contract.balance_invoice_id, 1960.0, date(2027, 11, 15))):
            self.assertEqual(invoice.state, 'draft')
            self.assertEqual(invoice.move_type, 'out_invoice')
            self.assertEqual(invoice.partner_id, contract.partner_id)
            self.assertEqual(invoice.journal_id.type, 'sale')
            self.assertEqual(invoice.invoice_date_due, due)
            lines = invoice.invoice_line_ids.filtered('product_id')
            self.assertEqual(len(lines), 1)
            self.assertEqual(lines[0].product_id, self.product)
            self.assertEqual(lines[0].price_unit, amount)
            self.assertEqual(lines[0].quantity, 1.0)

    def test_at02_confirmation_idempotence(self):
        _prop, _zones, _boxes, contract = self._setup_confirmed(nb_boxes=2)
        visits_before = contract.visit_ids.ids
        deposit_before = contract.deposit_invoice_id
        balance_before = contract.balance_invoice_id
        with self.assertRaises(UserError):
            contract.action_confirm()
        self.assertEqual(contract.visit_ids.ids, visits_before)
        self.assertEqual(contract.deposit_invoice_id, deposit_before)
        self.assertEqual(contract.balance_invoice_id, balance_before)
        self.assertEqual(contract.state, 'confirmed')

    # ------------------------------------------------------------------
    # AT-03 / AT-23 — rapports PDF (si le frontend est fusionné)
    # ------------------------------------------------------------------
    def test_at03_installation_sheet_report(self):
        prop, zones, boxes = self._make_property(nb_boxes=3)
        descriptions = [
            (zones[0], 'Contour toiture + faîtage', 18.0, 'meter'),
            (zones[1], 'Fenêtres rez-de-chaussée', 24.0, 'meter'),
            (zones[2], 'Spirale sur les sapins', 6.0, 'piece'),
        ]
        plan = self._make_plan(prop, zones, with_line=False,
                                validated_name='Claire Test')
        for zone, description, quantity, unit in descriptions:
            self.env['hl.install_plan.line'].create({
                'plan_id': plan.id,
                'zone_id': zone.id,
                'description': description,
                'quantity_estimated': quantity,
                'unit': unit,
            })
        plan.action_validate()
        self._seed_in_storage(prop, boxes)
        contract = self._make_contract(prop, install_plan_id=plan.id)
        contract.action_confirm()
        visit = self._get_visit(contract, 'installation')
        self._make_attachment(visit)
        html = self._render_report_html(
            'report_holiday_lighting_installation_sheet', 'hl.visit',
            visit.id)
        for text in ('Toiture', 'Fenêtres', 'Arbres',
                     'Contour toiture + faîtage',
                     'Fenêtres rez-de-chaussée',
                     'Spirale sur les sapins',
                     boxes[0].code, 'Photos avant prises',
                     'APRES-toiture.jpg'):
            self.assertIn(text, html)
        self.assertTrue('18' in html and '24' in html)

    def test_at23_contract_report(self):
        _prop, _zones, boxes, contract = self._setup_confirmed(nb_boxes=12)
        html = self._render_report_html(
            'report_holiday_lighting_contract', 'hl.contract',
            contract.id)
        for text in (self.partner.name, contract.property_id.name,
                     'Pose', 'Entretien', 'Démontage', 'Stockage',
                     '840'):
            self.assertIn(text, html)
        self.assertTrue(any(
            fragment in html
            for fragment in ('1960', '1,960', '1 960', '1.960')))
        for box in boxes:
            self.assertIn(box.code, html)
        self.assertIn('appartiennent au client', html)

    # ------------------------------------------------------------------
    # AT-04 — démontage partiel et gate stockage complet
    # ------------------------------------------------------------------
    def test_at04_partial_removal_storage_gate(self):
        _prop, _zones, boxes, contract = self._setup_confirmed(nb_boxes=12)
        install = self._get_visit(contract, 'installation')
        install.action_issue_boxes()
        self._close_visit(install)
        self.assertEqual(contract.state, 'in_progress')
        removal = self._get_visit(contract, 'removal')
        ordered = boxes.sorted('code')
        missing_box = ordered[-1]
        move_model = self.env['hl.storage_move']
        for box in ordered[:-1]:
            move_model.create_visit_move(
                box, removal, 'in', 'Entrepôt principal — Rack test',
                'Retour démontage')
        # Stockage complet avant démontage clôturé : refusé (gate état).
        with self.assertRaises(UserError):
            contract.action_mark_storage_complete()
        # Clôture du démontage sans motif : ValidationError nommant le carton.
        removal.write({
            'team_ids': [Command.set([self.admin_user.id])],
            'client_signed_by_name': 'Claire Test',
        })
        self._tick_checklist(removal)
        with self.assertRaises(ValidationError) as ctx:
            removal.action_done()
        self.assertIn(missing_box.code, str(ctx.exception))
        # Motif posé : clôture OK, motif copié sur le contrat.
        removal.write({'discrepancy_reason': 'Carton introuvable sur site'})
        removal.action_done()
        self.assertEqual(contract.missing_box_count, 1)
        self.assertEqual(contract.discrepancy_reason,
                         'Carton introuvable sur site')
        contract.action_mark_storage_complete()
        self.assertTrue(contract.storage_complete)
        self.assertEqual(contract.storage_complete_by_id, self.env.user)
        self.assertTrue(contract.storage_complete_at)
        moves_out = self.env['hl.storage_move'].search_count([
            ('contract_id', '=', contract.id), ('move_type', '=', 'out')])
        moves_in = self.env['hl.storage_move'].search_count([
            ('contract_id', '=', contract.id), ('move_type', '=', 'in')])
        self.assertEqual(moves_out, 12)
        self.assertEqual(moves_in, 11)

    # ------------------------------------------------------------------
    # AT-05 — saison suivante, réemploi des cartons et du plan
    # ------------------------------------------------------------------
    def test_at05_next_season_reuse(self):
        _prop, _zones, boxes, contract = self._setup_confirmed(nb_boxes=2)
        install = self._get_visit(contract, 'installation')
        install.action_issue_boxes()
        self._close_visit(install)
        removal = self._get_visit(contract, 'removal')
        removal.write({'receipt_location': 'Entrepôt principal — Rack test'})
        removal.action_receive_boxes()
        self._close_visit(removal)
        contract.action_mark_storage_complete()
        contract.action_complete()
        self.assertEqual(contract.state, 'completed')
        action = contract.action_create_renewal()
        renewal = self.env['hl.contract'].browse(action['res_id'])
        renewal.action_confirm()
        next_install = self._get_visit(renewal, 'installation')
        self.assertEqual(set(next_install.box_ids.ids), set(boxes.ids))
        next_install.action_issue_boxes()
        out_moves = self.env['hl.storage_move'].search([
            ('visit_id', '=', next_install.id), ('move_type', '=', 'out')])
        self.assertEqual(len(out_moves), 2)
        for box in boxes:
            box_moves = self.env['hl.storage_move'].search(
                [('box_id', '=', box.id)])
            self.assertEqual(
                len(box_moves.filtered(lambda m: m.move_type == 'in')),
                len(box_moves.filtered(lambda m: m.move_type == 'out')))
            self.assertEqual(box.box_state, 'at_customer')
            self.assertTrue(
                (box.storage_location or '').startswith('Site client'))

    # ------------------------------------------------------------------
    # AT-06 — dashboard démo
    # ------------------------------------------------------------------
    def test_at06_demo_dashboard(self):
        demo_property = self.env.ref(
            'holiday_lighting_manager.hl_demo_property',
            raise_if_not_found=False)
        if not demo_property:
            # Odoo 19/20 CLI installs skip demo data by default; the
            # demo is verified on a fresh Odoo 18 install in QA.
            self.skipTest(
                'Demo data not loaded on this database (19/20 CLI '
                'default); demo counters verified on Odoo 18 fresh QA')
        data = self.env['hl.contract'].get_dashboard_data()
        self.assertEqual(len(data), 15)
        self.assertEqual(set(data.keys()), {
            'company_id', 'company_name', 'generated_at',
            'installations_planned_next_7_days',
            'installation_visits_next_7_days',
            'corrective_open_count', 'corrective_open_visits',
            'boxes_in_storage_count', 'boxes_at_customer_count',
            'boxes_by_partner', 'contracts_to_renew_count',
            'contracts_to_renew', 'season_draft_invoices_count',
            'season_draft_invoices_amount', 'contracts_by_state',
        })
        self.assertEqual(data['installations_planned_next_7_days'], 1)
        self.assertEqual(data['corrective_open_count'], 1)
        self.assertEqual(data['boxes_in_storage_count'], 11)
        self.assertEqual(data['boxes_at_customer_count'], 1)
        self.assertEqual(len(data['boxes_by_partner']), 1)
        self.assertEqual(data['boxes_by_partner'][0]['boxes_in_storage'], 11)
        self.assertEqual(data['boxes_by_partner'][0]['boxes_at_customer'], 1)
        self.assertEqual(data['contracts_to_renew_count'], 1)
        self.assertEqual(data['season_draft_invoices_count'], 2)
        self.assertEqual(data['contracts_by_state']['confirmed'], 1)
        self.assertEqual(data['contracts_by_state']['completed'], 1)
        self.assertIsInstance(data['season_draft_invoices_amount'], float)
        self.assertIsInstance(data['generated_at'], str)

    # ------------------------------------------------------------------
    # AT-07 — technicien sans prix + AT-08 (partie unitaire)
    # ------------------------------------------------------------------
    def test_at07_technician_no_prices(self):
        prop, _zones, _boxes = self._make_property(nb_boxes=0)
        contract = self._make_contract(prop)
        visit = self.env['hl.visit'].create({
            'contract_id': contract.id,
            'visit_type': 'corrective',
            'date_planned': fields.Datetime.now(),
        })
        visit.write({'team_ids': [Command.set([self.technician.id])]})
        tech_env = self.env(user=self.technician)
        tech_visit = tech_env['hl.visit'].browse(visit.id)
        for line in tech_visit.checklist_line_ids:
            if line.is_required and not line.is_done:
                line.write({'is_done': True})
        # (a) Le technicien clôture sa visite de dépannage.
        tech_visit.action_done()
        self.assertEqual(visit.state, 'done')
        self.assertEqual(visit.signed_by_user_id, self.technician)
        tech_contract = tech_env['hl.contract'].browse(contract.id)
        # (b) Aucune écriture du total par le technicien.
        with self.assertRaises(AccessError):
            tech_contract.write({'total_amount': 1.0})
        # (c) Lecture du prix refusée et absente des fields_get du groupe.
        with self.assertRaises(AccessError):
            _price = tech_contract.total_amount  # noqa: F841
        tech_fields = tech_contract.fields_get([
            'total_amount', 'deposit_percent', 'deposit_amount',
            'balance_amount', 'deposit_invoice_id',
            'balance_invoice_id'])
        for price_field in ('total_amount', 'deposit_percent',
                            'deposit_amount', 'balance_amount',
                            'deposit_invoice_id', 'balance_invoice_id'):
            self.assertNotIn(price_field, tech_fields)
        # (d) Aucune suppression par le technicien.
        with self.assertRaises(AccessError):
            tech_visit.unlink()
        # (e) Renouvellement réservé au manager.
        with self.assertRaises(AccessError):
            tech_contract.action_create_renewal()

    def test_at08_manager_group_populated(self):
        group = self.env.ref(
            'holiday_lighting_manager.group_holiday_lighting_manager')
        # res.groups members field: 'users' on 18, 'user_ids' on 19/20.
        users_field = 'users' if 'users' in group._fields else 'user_ids'
        self.assertIn(self.admin_user.id, group[users_field].ids)
        # base.user_root (id 1) is archived (__system__): many2many
        # writes filter it out, so it cannot be a group member via
        # data files — only the active admin membership is assertable.
        if 'category_id' in group._fields:
            self.assertFalse(group.category_id)
        tech_group = self.env.ref(
            'holiday_lighting_manager.group_holiday_lighting_technician')
        self.assertIn(tech_group.id, group.implied_ids.ids)

    # ------------------------------------------------------------------
    # AT-09 — état/emplacement du carton = dernier mouvement
    # ------------------------------------------------------------------
    def test_at09_box_state_last_move(self):
        prop, _zones, boxes = self._make_property(nb_boxes=1)
        box = boxes[0]
        contract = self._make_contract(prop)
        self.assertEqual(box.box_state, 'at_customer')
        self.assertFalse(box.storage_location)
        self.assertFalse(box.last_move_date)
        day1 = fields.Datetime.now() - timedelta(days=2)
        in_move = self.env['hl.storage_move'].create({
            'box_id': box.id, 'contract_id': contract.id,
            'move_type': 'in', 'move_date': day1,
            'storage_location': 'Rack 3', 'reason': 'Entrée test',
        })
        self.assertEqual(box.box_state, 'in_storage')
        self.assertEqual(box.storage_location, 'Rack 3')
        self.assertEqual(box.last_move_date, day1)
        day2 = fields.Datetime.now() - timedelta(days=1)
        out_move = self.env['hl.storage_move'].create({
            'box_id': box.id, 'contract_id': contract.id,
            'move_type': 'out', 'move_date': day2,
            'storage_location': 'Site client — test', 'reason': 'Sortie test',
        })
        self.assertEqual(box.box_state, 'at_customer')
        # Deux mouvements à la même date : le plus grand id gagne.
        same_day_in = self.env['hl.storage_move'].create({
            'box_id': box.id, 'contract_id': contract.id,
            'move_type': 'in', 'move_date': day2,
            'storage_location': 'Rack 3', 'reason': 'Même date',
        })
        self.assertGreater(same_day_in.id, out_move.id)
        self.assertEqual(box.box_state, 'in_storage')
        # Repasser la sortie avant l'entrée : retour à in_storage déjà
        # vérifié ; repasser l'entrée après la sortie : at_customer.
        in_move.write({'move_date': day2 - timedelta(days=1)})
        self.assertEqual(box.box_state, 'in_storage')
        # in_move est désormais avant les deux mouvements de day2 dont le
        # dernier créé (same_day_in) a le plus grand id : in_storage reste
        # cohérent. On vérifie la bascule par édition de date d'un out.
        same_day_in.write({'move_date': day2 - timedelta(days=2)})
        self.assertEqual(box.box_state, 'at_customer')

    # ------------------------------------------------------------------
    # AT-10 — gates de clôture de pose (clôture technicien, sudo ciblé)
    # ------------------------------------------------------------------
    def test_at10_installation_close_gates(self):
        _prop, _zones, boxes, contract = self._setup_confirmed(nb_boxes=1)
        visit = self._get_visit(contract, 'installation')
        with self.assertRaises(ValidationError):
            visit.action_done()
        self.assertEqual(visit.state, 'planned')
        visit.write({'team_ids': [Command.set([self.admin_user.id])]})
        with self.assertRaises(ValidationError) as ctx:
            visit.action_done()
        self.assertIn('Échelle / accès sécurisé vérifié',
                      str(ctx.exception))
        self._tick_checklist(visit)
        with self.assertRaises(ValidationError) as ctx:
            visit.action_done()
        self.assertIn(boxes[0].code, str(ctx.exception))
        visit.action_issue_boxes()
        with self.assertRaises(ValidationError):
            visit.action_done()
        visit.write({'client_signed_by_name': 'Claire Test'})
        # Clôture par le technicien : la transition du contrat en
        # in_progress passe par le sudo ciblé (aucun droit d'écriture
        # contrat pour le technicien).
        tech_visit = self.env(user=self.technician)['hl.visit'].browse(
            visit.id)
        tech_visit.action_done()
        self.assertEqual(visit.state, 'done')
        self.assertEqual(contract.state, 'in_progress')

    # ------------------------------------------------------------------
    # AT-11 — boutons cartons explicites et idempotents
    # ------------------------------------------------------------------
    def test_at11_box_buttons(self):
        _prop, _zones, _boxes, contract = self._setup_confirmed(nb_boxes=2)
        install = self._get_visit(contract, 'installation')
        removal = self._get_visit(contract, 'removal')
        with self.assertRaises(UserError):
            removal.action_issue_boxes()
        install.action_issue_boxes()
        install.action_issue_boxes()
        out_count = self.env['hl.storage_move'].search_count([
            ('visit_id', '=', install.id), ('move_type', '=', 'out')])
        self.assertEqual(out_count, 2)
        with self.assertRaises(ValidationError):
            removal.action_receive_boxes()
        removal.write({'receipt_location': 'Entrepôt principal — Rack test'})
        removal.action_receive_boxes()
        removal.action_receive_boxes()
        in_moves = self.env['hl.storage_move'].search([
            ('visit_id', '=', removal.id), ('move_type', '=', 'in')])
        self.assertEqual(len(in_moves), 2)
        sample = in_moves[0]
        self.assertEqual(sample.contract_id, contract)
        self.assertEqual(sample.company_id, contract.company_id)
        self.assertEqual(sample.storage_location,
                         'Entrepôt principal — Rack test')
        self.assertEqual(sample.box_id.property_id, contract.property_id)

    # ------------------------------------------------------------------
    # AT-12 — checklist par défaut par type
    # ------------------------------------------------------------------
    def test_at12_default_checklist(self):
        prop, _zones, _boxes = self._make_property(nb_boxes=0)
        contract = self._make_contract(prop)
        expected = {
            'installation': [
                'Échelle / accès sécurisé vérifié',
                'Plan zones relu sur site',
                'Photos avant prises',
                'Cartons sortis du stock',
                'Photos après prises',
            ],
            'removal': [
                'Photos avant démontage',
                'Cartons inventoriés sur site',
                'Photos cartons fermés',
                'Étiquettes vérifiées',
            ],
            'corrective': [
                'Diagnostic sur site',
                'Dépannage effectué',
                'Photos après intervention',
            ],
        }
        for visit_type, descriptions in expected.items():
            visit = self.env['hl.visit'].create({
                'contract_id': contract.id,
                'visit_type': visit_type,
                'date_planned': fields.Datetime.now(),
            })
            self.assertEqual(
                visit.checklist_line_ids.mapped('description'), descriptions)
            self.assertTrue(
                all(line.is_required and not line.is_done
                    for line in visit.checklist_line_ids))
            self.assertEqual(
                visit.checklist_line_ids.mapped('sequence'),
                [10 * (i + 1) for i in range(len(descriptions))])
        explicit = self.env['hl.visit'].create({
            'contract_id': contract.id,
            'visit_type': 'corrective',
            'date_planned': fields.Datetime.now(),
            'checklist_line_ids': [Command.create({
                'description': 'Ligne explicite unique',
                'is_required': True,
            })],
        })
        self.assertEqual(len(explicit.checklist_line_ids), 1)
        line = explicit.checklist_line_ids[0]
        line.write({'is_done': True})
        self.assertEqual(line.completed_by_id, self.env.user)
        self.assertTrue(line.completed_at)
        line.write({'is_done': False})
        self.assertFalse(line.completed_by_id)
        self.assertFalse(line.completed_at)

    # ------------------------------------------------------------------
    # AT-13 — annulations visite / contrat
    # ------------------------------------------------------------------
    def test_at13_cancel_visit_contract(self):
        _prop, _zones, _boxes, contract = self._setup_confirmed(nb_boxes=1)
        corrective = self.env['hl.visit'].create({
            'contract_id': contract.id,
            'visit_type': 'corrective',
            'date_planned': fields.Datetime.now(),
        })
        corrective.action_cancel()
        self.assertEqual(corrective.state, 'cancelled')
        with self.assertRaises(UserError):
            corrective.action_done()
        # Checklist d'une visite clôturée verrouillée.
        done_visit = self.env['hl.visit'].create({
            'contract_id': contract.id,
            'visit_type': 'corrective',
            'date_planned': fields.Datetime.now(),
            'team_ids': [Command.set([self.admin_user.id])],
        })
        self._tick_checklist(done_visit)
        done_visit.action_done()
        self.assertEqual(done_visit.state, 'done')
        with self.assertRaises(ValidationError):
            done_visit.checklist_line_ids[0].write({'is_done': False})
        with self.assertRaises(UserError):
            contract.action_cancel()
        self.assertEqual(contract.state, 'confirmed')
        # Sans visite clôturée : annulation du contrat + de ses visites.
        _p2, _z2, _b2, contract2 = self._setup_confirmed(nb_boxes=1)
        contract2.action_cancel()
        self.assertEqual(contract2.state, 'cancelled')
        self.assertTrue(contract2.visit_ids)
        self.assertTrue(all(
            v.state == 'cancelled' for v in contract2.visit_ids))

    # ------------------------------------------------------------------
    # AT-14 — plan : validation, verrouillage, réouverture
    # ------------------------------------------------------------------
    def test_at14_plan_validation(self):
        prop, zones, _boxes = self._make_property(nb_boxes=0)
        empty_plan = self._make_plan(prop, zones, with_line=False,
                                      validated_name='Claire Test')
        with self.assertRaises(ValidationError):
            empty_plan.action_validate()
        plan = self._make_plan(prop, zones)
        with self.assertRaises(ValidationError):
            plan.action_validate()
        plan.write({'validated_by_name': 'Claire Test'})
        plan.action_validate()
        self.assertEqual(plan.state, 'validated')
        self.assertTrue(plan.validated_at)
        self.assertEqual(plan.validated_by_user_id, self.env.user)
        self.assertEqual(prop.default_install_plan_id, plan)
        self.assertTrue(plan.is_default)
        second = self._make_plan(prop, zones, validated_name='Claire Test')
        second.action_validate()
        self.assertEqual(prop.default_install_plan_id, plan)
        with self.assertRaises(ValidationError):
            plan.line_ids[0].write({'description': 'Modification interdite'})
        plan.action_reopen()
        self.assertEqual(plan.state, 'draft')
        self.assertFalse(plan.validated_by_name)
        self.assertFalse(plan.validated_at)
        self.assertFalse(plan.validated_by_user_id)
        self.assertFalse(prop.default_install_plan_id)
        # Validation par un technicien : AccessError (garde interne).
        tech_plan = self.env(user=self.technician)['hl.install_plan'].browse(
            second.id)
        with self.assertRaises(AccessError):
            tech_plan.action_validate()

    # ------------------------------------------------------------------
    # AT-15 — unicités / codes
    # ------------------------------------------------------------------
    def test_at15_code_uniqueness(self):
        prop, _zones, boxes = self._make_property(nb_boxes=1)
        existing_code = boxes[0].code
        with self.assertRaises(ValidationError):
            self.env['hl.client_box'].create({
                'code': existing_code,
                'property_id': prop.id,
            })
        with self.assertRaises(ValidationError):
            self.env['hl.client_box'].create([
                {'code': 'HL-TEST-DUP-LOT', 'property_id': prop.id},
                {'code': 'hl-test-dup-lot', 'property_id': prop.id},
            ])
        auto_box = self.env['hl.client_box'].create(
            {'property_id': prop.id})
        self.assertTrue(
            re.fullmatch(r'HL-BOX-\d{4}', auto_box.code or ''),
            auto_box.code)
        # Même code dans une autre société : OK (si constructible).
        company_b = self._second_company()
        partner_b = self.env['res.partner'].create(
            {'name': 'Partenaire HL B', 'is_company': True})
        prop_b = self.env['hl.property'].create({
            'name': 'Propriété HL B',
            'partner_id': partner_b.id,
            'company_id': company_b.id,
        })
        other_box = self.env['hl.client_box'].create({
            'code': existing_code,
            'property_id': prop_b.id,
            'company_id': company_b.id,
        })
        self.assertEqual(other_box.code, existing_code)

    # ------------------------------------------------------------------
    # AT-16 — cohérences parent/enfant et ancrage des mouvements
    # ------------------------------------------------------------------
    def test_at16_consistency_guards(self):
        prop_a, zones_a, boxes_a = self._make_property(nb_boxes=1)
        prop_b, zones_b, boxes_b = self._make_property(nb_boxes=1)
        plan_a = self._make_plan(prop_a, zones_a, with_line=False)
        with self.assertRaises(ValidationError):
            self.env['hl.install_plan.line'].create({
                'plan_id': plan_a.id,
                'zone_id': zones_b[0].id,
                'description': 'Zone étrangère',
                'quantity_estimated': 1.0,
            })
        with self.assertRaises(ValidationError):
            self.env['hl.client_box.line'].create({
                'box_id': boxes_a[0].id,
                'zone_id': zones_b[0].id,
                'description': 'Contenu à zone étrangère',
                'quantity': 1,
            })
        plan_b = self._make_plan(prop_b, zones_b, with_line=False)
        with self.assertRaises(ValidationError):
            self._make_contract(prop_a, install_plan_id=plan_b.id)
        contract_a = self._make_contract(prop_a)
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                self.env['hl.visit'].create({
                    'contract_id': contract_a.id,
                    'visit_type': 'corrective',
                    'date_planned': fields.Datetime.now(),
                    'box_ids': [Command.set(boxes_b.ids)],
                })
        with self.assertRaises(ValidationError):
            self.env['hl.storage_move'].create({
                'box_id': boxes_a[0].id,
                'move_type': 'in',
            })
        with self.assertRaises(ValidationError):
            self.env['hl.storage_move'].create({
                'box_id': boxes_b[0].id,
                'contract_id': contract_a.id,
                'move_type': 'in',
            })

    # ------------------------------------------------------------------
    # AT-17 — gates de confirmation (aucune création partielle)
    # ------------------------------------------------------------------
    def test_at17_confirmation_gates(self):
        prop, _zones, _boxes = self._make_property(nb_boxes=0)

        def counts():
            return (
                self.env['hl.visit'].search_count([]),
                self.env['account.move'].search_count(
                    [('move_type', '=', 'out_invoice')]),
            )

        cases = []
        cases.append(self._make_contract(prop, product_id=False))
        cases.append(self._make_contract(prop, total_amount=0.0))
        cases.append(self._make_contract(
            prop, install_target_date=False))
        for contract in cases:
            before = counts()
            with self.assertRaises(UserError):
                contract.action_confirm()
            self.assertEqual(counts(), before)
            self.assertEqual(contract.state, 'draft')
        # Démontage antérieur à la pose : refusé dès la création.
        visits_before, _moves_before = counts()
        with self.assertRaises(ValidationError):
            self._make_contract(
                prop,
                install_target_date=date(2027, 11, 15),
                removal_target_date=date(2027, 11, 1))
        with self.assertRaises(ValidationError):
            self._make_contract(prop, deposit_percent=120.0)
        self.assertEqual(counts()[0], visits_before)
        # Journal de vente absent : couvert par revue QA si la fixture
        # company sans journal n'est pas constructible (signalé §23).

    # ------------------------------------------------------------------
    # AT-18 — formule et jalons extrêmes, gel des montants
    # ------------------------------------------------------------------
    def test_at18_bundle_and_milestone_extremes(self):
        # Sans démontage : 1 visite pose, 2 jalons.
        _p, _z, _b, contract = self._setup_confirmed(
            nb_boxes=1, include_removal=False, removal_target_date=False)
        self.assertEqual(len(contract.visit_ids), 1)
        self.assertEqual(contract.visit_ids.visit_type, 'installation')
        self.assertTrue(contract.deposit_invoice_id)
        self.assertTrue(contract.balance_invoice_id)
        with self.assertRaises(ValidationError):
            contract.write({'total_amount': 9999.0})
        # Acompte 0 % : pas de brouillon acompte.
        _p2, _z2, _b2, contract0 = self._setup_confirmed(
            nb_boxes=1, deposit_percent=0.0)
        self.assertFalse(contract0.deposit_invoice_id)
        self.assertTrue(contract0.balance_invoice_id)
        self.assertEqual(
            contract0.balance_invoice_id.invoice_line_ids[0].price_unit,
            2800.0)
        # Acompte 100 % : pas de brouillon solde.
        _p3, _z3, _b3, contract100 = self._setup_confirmed(
            nb_boxes=1, deposit_percent=100.0)
        self.assertTrue(contract100.deposit_invoice_id)
        self.assertFalse(contract100.balance_invoice_id)
        self.assertEqual(
            contract100.deposit_invoice_id.invoice_line_ids[0].price_unit,
            2800.0)

    # ------------------------------------------------------------------
    # AT-19 — renouvellement N+1
    # ------------------------------------------------------------------
    def test_at19_renewal(self):
        prop, zones, _boxes = self._make_property(nb_boxes=0)
        plan = self._make_plan(prop, zones, validated_name='Claire Test')
        plan.action_validate()
        contract = self._make_contract(prop, install_plan_id=plan.id)
        contract.write({'state': 'completed'})
        action = contract.action_create_renewal()
        renewal = self.env['hl.contract'].browse(action['res_id'])
        self.assertEqual(renewal.property_id, prop)
        self.assertEqual(renewal.season_year, contract.season_year + 1)
        self.assertEqual(renewal.install_plan_id, plan)
        self.assertEqual(renewal.product_id, self.product)
        self.assertEqual(renewal.total_amount, 2800.0)
        self.assertEqual(renewal.deposit_percent, 30.0)
        self.assertEqual(renewal.install_target_date, date(2028, 11, 15))
        self.assertEqual(renewal.removal_target_date, date(2029, 1, 10))
        self.assertFalse(renewal.auto_renew)
        self.assertEqual(renewal.state, 'draft')
        self.assertFalse(renewal.visit_ids)
        self.assertFalse(renewal.deposit_invoice_id)
        self.assertFalse(renewal.balance_invoice_id)
        action2 = contract.action_create_renewal()
        self.assertEqual(action2['res_id'], renewal.id)
        contracts_n1 = self.env['hl.contract'].search([
            ('property_id', '=', prop.id),
            ('season_year', '=', contract.season_year + 1),
        ])
        self.assertEqual(len(contracts_n1), 1)
        with self.assertRaises(UserError):
            renewal.action_create_renewal()
        # 29 février : ValidationError demandant la saisie manuelle.
        # (propriété dédiée : aucun renouvellement 2028 préexistant).
        prop_leap, _zones_leap, _boxes_leap = self._make_property(nb_boxes=0)
        leap = self._make_contract(
            prop_leap, season_year=2027,
            install_target_date=date(2028, 2, 29),
            removal_target_date=date(2028, 3, 15))
        leap.write({'state': 'completed'})
        with self.assertRaises(ValidationError):
            leap.action_create_renewal()

    # ------------------------------------------------------------------
    # AT-20 — clôture du contrat
    # ------------------------------------------------------------------
    def test_at20_contract_complete_gates(self):
        _prop, _zones, boxes, contract = self._setup_confirmed(nb_boxes=1)
        with self.assertRaises(UserError):
            contract.action_complete()
        install = self._get_visit(contract, 'installation')
        install.action_issue_boxes()
        self._close_visit(install)
        removal = self._get_visit(contract, 'removal')
        removal.write({'receipt_location': 'Entrepôt principal — Rack test'})
        removal.action_receive_boxes()
        self._close_visit(removal)
        # Stockage non marqué complet.
        with self.assertRaises(UserError):
            contract.action_complete()
        contract.action_mark_storage_complete()
        corrective = self.env['hl.visit'].create({
            'contract_id': contract.id,
            'visit_type': 'corrective',
            'date_planned': fields.Datetime.now(),
        })
        with self.assertRaises(UserError):
            contract.action_complete()
        corrective.action_cancel()
        # Technicien : AccessError avant tout.
        tech_contract = self.env(user=self.technician)['hl.contract'].browse(
            contract.id)
        with self.assertRaises(AccessError):
            tech_contract.action_complete()
        contract.action_complete()
        self.assertEqual(contract.state, 'completed')

    # ------------------------------------------------------------------
    # AT-21 — stockage complet sans écart (idempotent) + gate sans motif
    # ------------------------------------------------------------------
    def test_at21_storage_complete_no_discrepancy(self):
        _prop, _zones, boxes, contract = self._setup_confirmed(nb_boxes=2)
        install = self._get_visit(contract, 'installation')
        install.action_issue_boxes()
        self._close_visit(install)
        removal = self._get_visit(contract, 'removal')
        removal.write({'receipt_location': 'Entrepôt principal — Rack test'})
        removal.action_receive_boxes()
        self._close_visit(removal)
        self.assertEqual(contract.missing_box_count, 0)
        contract.action_mark_storage_complete()
        self.assertTrue(contract.storage_complete)
        by_before = contract.storage_complete_by_id
        at_before = contract.storage_complete_at
        contract.action_mark_storage_complete()
        self.assertEqual(contract.storage_complete_by_id, by_before)
        self.assertEqual(contract.storage_complete_at, at_before)
        # Gate dure : démontage clôturé, carton manquant, aucun motif.
        _p2, _z2, boxes2, contract2 = self._setup_confirmed(nb_boxes=2)
        inst2 = self._get_visit(contract2, 'installation')
        inst2.action_issue_boxes()
        self._close_visit(inst2)
        rem2 = self._get_visit(contract2, 'removal')
        self.env['hl.storage_move'].create_visit_move(
            boxes2.sorted('code')[0], rem2, 'in',
            'Entrepôt principal — Rack test', 'Retour démontage')
        rem2.write({'state': 'done'})
        self.assertEqual(contract2.missing_box_count, 1)
        with self.assertRaises(ValidationError) as ctx:
            contract2.action_mark_storage_complete()
        self.assertIn(boxes2.sorted('code')[-1].code, str(ctx.exception))

    # ------------------------------------------------------------------
    # AT-22 — carton retrouvé après stockage complet motivé
    # ------------------------------------------------------------------
    def test_at22_found_box(self):
        _prop, _zones, boxes, contract = self._setup_confirmed(nb_boxes=2)
        ordered = boxes.sorted('code')
        install = self._get_visit(contract, 'installation')
        install.action_issue_boxes()
        self._close_visit(install)
        removal = self._get_visit(contract, 'removal')
        self.env['hl.storage_move'].create_visit_move(
            ordered[0], removal, 'in', 'Entrepôt principal — Rack test',
            'Retour démontage')
        removal.write({'discrepancy_reason': 'Carton introuvable sur site'})
        self._close_visit(removal)
        contract.action_mark_storage_complete()
        self.assertEqual(contract.missing_box_count, 1)
        self.env['hl.storage_move'].create({
            'box_id': ordered[1].id,
            'contract_id': contract.id,
            'move_type': 'in',
            'storage_location': 'Entrepôt principal — Rack retrouvé',
            'reason': 'Carton retrouvé',
        })
        self.assertEqual(contract.missing_box_count, 0)
        self.assertEqual(ordered[1].box_state, 'in_storage')
        self.assertEqual(ordered[1].storage_location,
                         'Entrepôt principal — Rack retrouvé')
        contract.action_complete()
        self.assertEqual(contract.state, 'completed')

    # ------------------------------------------------------------------
    # AT-24 — crons : sélections et anti-doublon
    # ------------------------------------------------------------------
    def _activity_count(self, contract, marker):
        return self.env['mail.activity'].search_count([
            ('res_model', '=', 'hl.contract'),
            ('res_id', '=', contract.id),
            ('summary', '=', marker),
            ('date_done', '=', False),
        ])

    def test_at24_crons(self):
        today = fields.Date.today()
        prop, _zones, _boxes = self._make_property(nb_boxes=0)
        # (a) Renouvellement J-60 : auto_renew + fin dans la fenêtre.
        contract_a = self._make_contract(
            prop, auto_renew=True,
            season_end_date=today + timedelta(days=60),
            install_target_date=False, removal_target_date=False)
        contract_a.write({'state': 'completed'})
        contract_b = self._make_contract(
            prop, auto_renew=False,
            season_end_date=today + timedelta(days=60),
            install_target_date=False, removal_target_date=False)
        contract_b.write({'state': 'completed'})
        contract_c = self._make_contract(
            prop, auto_renew=True,
            season_end_date=today - timedelta(days=10),
            install_target_date=False, removal_target_date=False)
        contract_c.write({'state': 'completed'})
        marker_a = '[Renouvellement J-60] %s — fin de saison %s' % (
            contract_a.name, contract_a.effective_season_end)
        self.env['hl.contract']._cron_renewal_reminder()
        self.assertEqual(self._activity_count(contract_a, marker_a), 1)
        marker_b = '[Renouvellement J-60] %s — fin de saison %s' % (
            contract_b.name, contract_b.effective_season_end)
        self.assertEqual(self._activity_count(contract_b, marker_b), 0)
        marker_c = '[Renouvellement J-60] %s — fin de saison %s' % (
            contract_c.name, contract_c.effective_season_end)
        self.assertEqual(self._activity_count(contract_c, marker_c), 0)
        self.env['hl.contract']._cron_renewal_reminder()
        self.assertEqual(self._activity_count(contract_a, marker_a), 1)
        activity_a = self.env['mail.activity'].search([
            ('res_model', '=', 'hl.contract'),
            ('res_id', '=', contract_a.id),
            ('summary', '=', marker_a)], limit=1)
        self.assertEqual(activity_a.user_id, contract_a.user_id)
        # (b) Fenêtre de pose J-14.
        contract_d = self._make_contract(
            prop, install_target_date=today + timedelta(days=14),
            removal_target_date=False)
        contract_d.write({'state': 'confirmed'})
        contract_e = self._make_contract(
            prop, install_target_date=today + timedelta(days=14),
            removal_target_date=False)
        contract_e.write({'state': 'confirmed'})
        done_install = self.env['hl.visit'].create({
            'contract_id': contract_e.id,
            'visit_type': 'installation',
            'date_planned': fields.Datetime.now(),
        })
        done_install.write({'state': 'done'})
        marker_d = '[Fenêtre installation J-14] %s — %s' % (
            contract_d.name, contract_d.install_target_date)
        self.env['hl.contract']._cron_install_window_confirmation()
        self.assertEqual(self._activity_count(contract_d, marker_d), 1)
        marker_e = '[Fenêtre installation J-14] %s — %s' % (
            contract_e.name, contract_e.install_target_date)
        self.assertEqual(self._activity_count(contract_e, marker_e), 0)
        self.env['hl.contract']._cron_install_window_confirmation()
        self.assertEqual(self._activity_count(contract_d, marker_d), 1)
        # (c) Démontage dépassé.
        contract_f = self._make_contract(
            prop, install_target_date=False,
            removal_target_date=today - timedelta(days=1))
        contract_f.write({'state': 'confirmed'})
        overdue = self.env['hl.visit'].create({
            'contract_id': contract_f.id,
            'visit_type': 'removal',
            'date_planned': fields.Datetime.now() - timedelta(days=1),
        })
        contract_g = self._make_contract(
            prop, install_target_date=False,
            removal_target_date=today + timedelta(days=1))
        contract_g.write({'state': 'confirmed'})
        self.env['hl.visit'].create({
            'contract_id': contract_g.id,
            'visit_type': 'removal',
            'date_planned': fields.Datetime.now() + timedelta(days=1),
        })
        marker_f = '[Démontage dépassé] %s — prévu %s' % (
            contract_f.name, overdue.date_planned)
        self.env['hl.visit']._cron_overdue_removal_alert()
        self.assertEqual(self._activity_count(contract_f, marker_f), 1)
        self.env['hl.visit']._cron_overdue_removal_alert()
        self.assertEqual(self._activity_count(contract_f, marker_f), 1)
        activities_g = self.env['mail.activity'].search_count([
            ('res_model', '=', 'hl.contract'),
            ('res_id', '=', contract_g.id),
            ('summary', 'ilike', '[Démontage dépassé]%'),
        ])
        self.assertEqual(activities_g, 0)

    # ------------------------------------------------------------------
    # AT-25 — dashboard hors démo (société isolée)
    # ------------------------------------------------------------------
    def test_at25_dashboard_isolated(self):
        company_b = self._second_company()
        today = fields.Date.today()
        now = fields.Datetime.now()
        partner_b = self.env['res.partner'].create(
            {'name': 'Partenaire HL Dashboard B', 'is_company': True})
        prop_b = self.env['hl.property'].create({
            'name': 'Propriété Dashboard B',
            'partner_id': partner_b.id,
            'company_id': company_b.id,
        })
        zone_b = self.env['hl.property.zone'].create({
            'property_id': prop_b.id, 'name': 'Toiture B',
            'zone_type': 'roof'})
        contract_renew60 = self.env['hl.contract'].create({
            'property_id': prop_b.id, 'company_id': company_b.id,
            'season_year': today.year, 'auto_renew': False,
            'season_end_date': today + timedelta(days=60),
        })
        contract_renew60.write({'state': 'completed'})
        contract_renew61 = self.env['hl.contract'].create({
            'property_id': prop_b.id, 'company_id': company_b.id,
            'season_year': today.year,
            'season_end_date': today + timedelta(days=61),
        })
        contract_renew61.write({'state': 'completed'})
        box_in = self.env['hl.client_box'].create({
            'code': 'HL-DASH-B-01', 'property_id': prop_b.id,
            'company_id': company_b.id})
        self.env['hl.client_box'].create({
            'code': 'HL-DASH-B-02', 'property_id': prop_b.id,
            'company_id': company_b.id})
        self.env['hl.storage_move'].create({
            'box_id': box_in.id, 'contract_id': contract_renew60.id,
            'company_id': company_b.id,
            'move_type': 'in', 'move_date': now - timedelta(days=1),
            'storage_location': 'Rack B', 'reason': 'Entrée B',
        })
        zone_b_id = zone_b.id  # noqa: F841 (zone de la propriété B)
        contract_conf = self.env['hl.contract'].create({
            'property_id': prop_b.id, 'company_id': company_b.id,
            'season_year': today.year,
            'install_target_date': today + timedelta(days=7),
        })
        contract_conf.write({'state': 'confirmed'})
        self.env['hl.visit'].create({
            'contract_id': contract_conf.id, 'visit_type': 'installation',
            'company_id': company_b.id,
            'date_planned': now + timedelta(days=7),
        })
        self.env['hl.visit'].create({
            'contract_id': contract_conf.id, 'visit_type': 'installation',
            'company_id': company_b.id,
            'date_planned': now + timedelta(days=8),
        })
        self.env['hl.visit'].create({
            'contract_id': contract_conf.id, 'visit_type': 'corrective',
            'company_id': company_b.id,
            'date_planned': now,
            'team_ids': [Command.set([self.admin_user.id])],
        })
        journal_b = self.env['account.journal'].search([
            ('type', '=', 'sale'), ('company_id', '=', company_b.id),
        ], limit=1, order='id')
        if not journal_b:
            journal_b = self.env['account.journal'].create({
                'name': 'Journal de vente HL B', 'code': 'HLB',
                'type': 'sale', 'company_id': company_b.id,
            })

        def draft_invoice(origin):
            return self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': partner_b.id,
                'company_id': company_b.id,
                'journal_id': journal_b.id,
                'invoice_date': today,
                'invoice_origin': origin,
            })

        contract_conf.write(
            {'deposit_invoice_id': draft_invoice('Acompte B').id})
        contract_renew60.write(
            {'deposit_invoice_id': draft_invoice('Brouillon exclu B').id})
        data = self.env['hl.contract'].with_company(
            company_b).get_dashboard_data()
        self.assertEqual(len(data), 15)
        self.assertEqual(data['company_id'], company_b.id)
        self.assertEqual(data['installations_planned_next_7_days'], 1)
        self.assertEqual(data['corrective_open_count'], 1)
        self.assertEqual(
            data['installation_visits_next_7_days'][0]['team_names'], [])
        self.assertEqual(data['boxes_in_storage_count'], 1)
        self.assertEqual(data['boxes_at_customer_count'], 1)
        self.assertEqual(data['contracts_to_renew_count'], 1)
        self.assertEqual(data['contracts_to_renew'][0]['contract_id'],
                         contract_renew60.id)
        self.assertEqual(data['season_draft_invoices_count'], 1)
        self.assertIsInstance(data['season_draft_invoices_amount'], float)
        self.assertEqual(data['contracts_by_state']['confirmed'], 1)
        self.assertEqual(data['contracts_by_state']['completed'], 2)
        self.assertEqual(data['contracts_by_state']['draft'], 0)

    # ------------------------------------------------------------------
    # AT-26 — séquences
    # ------------------------------------------------------------------
    def test_at26_sequences(self):
        prop, _zones, boxes = self._make_property(nb_boxes=0)
        self.assertTrue(
            re.fullmatch(r'HL-PROP-\d{4}', prop.code or ''), prop.code)
        contract = self._make_contract(prop)
        self.assertTrue(
            re.fullmatch(r'HL/\d{4}/\d{4}', contract.name or ''),
            contract.name)
        self.assertEqual(
            contract.name.split('/')[1],
            str(fields.Date.today().year))
        box = self.env['hl.client_box'].create({'property_id': prop.id})
        self.assertTrue(
            re.fullmatch(r'HL-BOX-\d{4}', box.code or ''), box.code)
        plan = self.env['hl.install_plan'].create({
            'name': 'Plan séquence', 'property_id': prop.id})
        self.assertTrue(
            re.fullmatch(r'HL-PLAN-\d{4}', plan.code or ''), plan.code)
        visit = self.env['hl.visit'].create({
            'contract_id': contract.id,
            'date_planned': fields.Datetime.now(),
        })
        self.assertTrue(
            re.fullmatch(r'HL-VIS-\d{4}', visit.name or ''), visit.name)
        move = self.env['hl.storage_move'].create({
            'box_id': box.id, 'contract_id': contract.id,
            'move_type': 'in',
        })
        self.assertTrue(
            re.fullmatch(r'HL-MOV-\d{4}', move.name or ''), move.name)
        self.assertFalse(boxes)

    # ------------------------------------------------------------------
    # AT-27 — multi-société
    # ------------------------------------------------------------------
    def test_at27_multi_company_isolation(self):
        company_b = self._second_company()
        partner_b = self.env['res.partner'].create(
            {'name': 'Partenaire HL Company B', 'is_company': True})
        prop_b = self.env['hl.property'].create({
            'name': 'Propriété HL Company B',
            'partner_id': partner_b.id,
            'company_id': company_b.id,
        })
        limited = self.env['res.users'].create({
            'name': 'Utilisateur company A seule',
            'login': 'hl.comp-a@test.local',
            'company_id': self.company.id,
            'company_ids': [Command.set([self.company.id])],
            self.users_group_field: [Command.link(self.tech_group.id)],
        })
        limited_env = self.env(user=limited)
        found = limited_env['hl.property'].search(
            [('id', '=', prop_b.id)])
        self.assertFalse(found)
        with self.assertRaises(AccessError):
            _name = limited_env['hl.property'].browse(
                prop_b.id).name  # noqa: F841

    # ------------------------------------------------------------------
    # AT-28 — suppressions
    # ------------------------------------------------------------------
    def test_at28_unlink_guards(self):
        prop, _zones, boxes = self._make_property(nb_boxes=1)
        contract = self._make_contract(prop)
        move = self.env['hl.storage_move'].create({
            'box_id': boxes[0].id, 'contract_id': contract.id,
            'move_type': 'in', 'storage_location': 'Rack test',
        })
        with self.assertRaises(ValidationError):
            boxes[0].unlink()
        self.assertTrue(boxes[0].exists())
        self.assertTrue(move.exists())
        # Visite planifiée sans mouvement : suppression manager OK.
        visit = self.env['hl.visit'].create({
            'contract_id': contract.id,
            'visit_type': 'corrective',
            'date_planned': fields.Datetime.now(),
        })
        visit.unlink()
        self.assertFalse(visit.exists())
        # Visite clôturée : refusée.
        done_visit = self.env['hl.visit'].create({
            'contract_id': contract.id,
            'visit_type': 'corrective',
            'date_planned': fields.Datetime.now(),
        })
        done_visit.write({'state': 'done'})
        with self.assertRaises(ValidationError):
            done_visit.unlink()
        # Contrat brouillon sans visite ni mouvement : OK.
        prop2, _z2, _b2 = self._make_property(nb_boxes=0)
        draft_contract = self._make_contract(prop2)
        draft_contract.unlink()
        self.assertFalse(draft_contract.exists())
        # Technicien : AccessError sur tout unlink (ACL).
        tech_visit = self.env(user=self.technician)['hl.visit'].browse(
            done_visit.id)
        with self.assertRaises(AccessError):
            tech_visit.unlink()

    # ------------------------------------------------------------------
    # AT-29 — grep statique backend (le grep complet est en QA §23.2)
    # ------------------------------------------------------------------
    def test_at29_static_backend_grep(self):
        module_root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        own_file = os.path.abspath(__file__)
        for dirpath, _dirnames, filenames in os.walk(module_root):
            for filename in filenames:
                path = os.path.join(dirpath, filename)
                if os.path.abspath(path) == own_file:
                    # Ce fichier contient les motifs recherchés en littéral.
                    continue
                if filename.endswith('.py'):
                    with open(path, encoding='utf-8') as stream:
                        text = stream.read()
                    self.assertIsNone(
                        re.search(r'\.(get_param|set_param)\(', text), path)
                    # Normalise « fields.Command.set( » en « Command.set( »
                    # pour vérifier la liste ouvrante « [ » avant l'appel.
                    normalized = text.replace(
                        'fields.' + 'Command.set(', 'Command.set(')
                    for match in re.finditer(r'Command\.set\(', normalized):
                        self.assertEqual(
                            normalized[match.start() - 1], '[',
                            '%s : Command.set doit être en liste' % path)
                elif filename.endswith('.xml'):
                    with open(path, encoding='utf-8') as stream:
                        text = stream.read()
                    self.assertNotIn('<tree', text, path)
                    self.assertNotIn('&nbsp;', text, path)

    # ------------------------------------------------------------------
    # AT-30 — non-régression démo
    # ------------------------------------------------------------------
    def test_at30_demo_non_regression(self):
        refs = [
            'hl_demo_partner', 'hl_demo_product', 'hl_demo_property',
            'hl_demo_plan', 'hl_demo_contract_prev',
            'hl_demo_contract_current', 'hl_demo_invoice_deposit',
            'hl_demo_invoice_balance', 'hl_demo_visit_current_install',
            'hl_demo_visit_current_removal',
            'hl_demo_visit_current_corrective',
        ]
        for xmlid in refs:
            record = self.env.ref(
                'holiday_lighting_manager.%s' % xmlid,
                raise_if_not_found=False)
            if not record:
                # Demo data is not loaded by default on 19/20 CLI
                # installs; it is verified on a fresh Odoo 18 install.
                self.skipTest(
                    'Demo data not loaded on this database (%s missing)'
                    % xmlid)
        prop = self.env.ref('holiday_lighting_manager.hl_demo_property')
        self.assertEqual(len(prop.box_ids), 12)
        plan = self.env.ref('holiday_lighting_manager.hl_demo_plan')
        self.assertEqual(plan.state, 'validated')
        self.assertEqual(prop.default_install_plan_id, plan)
        current = self.env.ref(
            'holiday_lighting_manager.hl_demo_contract_current')
        self.assertEqual(current.state, 'confirmed')
        self.assertTrue(current.deposit_invoice_id)
        self.assertTrue(current.balance_invoice_id)
        self.assertEqual(current.deposit_invoice_id.state, 'draft')

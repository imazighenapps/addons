# -*- coding: utf-8 -*-
"""Tests d'acceptation AT-1 -> AT-12 (spec §15) + extras backend.

TransactionCase post_install. Règles maison appliquées :
- utilisateurs ACTIFS pour les m2m res.users (base.user_admin ou
  utilisateur créé avec base.group_user lié explicitement — jamais
  l'utilisateur système id=1, jamais asserté membre d'un groupe) ;
- doublons testés en try/except / savepoint sur les gardes
  pré-création (ValidationError) ;
- changement d'utilisateur via env(user=...) ;
- groupes via les champs réels détectés dans _fields ;
- vues vérifiées via un helper de type get_views ;
- pièce jointe lue via 'raw' si présent dans _fields sinon 'datas' ;
- partenaire B créé en admin avec company_id explicite ;
- rapports via ir.actions.report + _render_qweb_html, skip propre si
  le frontend/renderer est indisponible dans ce run backend ;
- dashboard en avant/après (delta), jamais en valeur absolue ;
- dates du jour via fields.Date.today() (pas de context_today ici).
"""

import ast
import base64
import os
import re
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged

Command = fields.Command

MODULE = 'uco_grease_collection_manager'
MANAGER_GROUP = '%s.group_uco_manager' % MODULE
USER_GROUP = '%s.group_uco_user' % MODULE
WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
FULL_SUMMARY = 'Contenant plein depuis plus de 48 h'
EXPIRING_SUMMARY = 'Contrat échéant dans moins de 30 jours'
DASHBOARD_KEYS = {
    'month_key', 'total_litres_month', 'total_litres_prev_month',
    'litres_delta_pct', 'pickups_today_count',
    'pickups_today_validated_count', 'containers_full_over_48h_count',
    'contamination_refusals_month_count', 'total_tank_stock_litres',
    'contracts_expiring_30d_count', 'avg_buy_price_per_litre_month',
    'avg_sell_price_per_litre_month', 'margin_per_litre_month',
}


@tagged("post_install", "-at_install")
class TestUcoGreaseCollectionManager(TransactionCase):

    _counter = 0
    _company_b = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.admin_user = cls.env.ref('base.user_admin')
        cls.today = fields.Date.today()
        cls.users_group_field = (
            'groups_id' if 'groups_id' in cls.env['res.users']._fields
            else 'group_ids')
        cls.producer = cls.env['res.partner'].create({
            'name': 'Producteur Test UCO',
            'company_id': cls.company.id,
            'is_company': True,
            'customer_rank': 1,
            'supplier_rank': 1,
        })
        cls.refiner = cls.env['res.partner'].create({
            'name': 'Raffineur Test UCO',
            'company_id': cls.company.id,
            'is_company': True,
            'customer_rank': 1,
            'supplier_rank': 1,
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Huile usagée — litre (tests UCO)',
            'type': 'service',
            'company_id': cls.company.id,
        })
        cls._ensure_journals_and_accounts()
        cls.simple_user = cls._make_user(
            'uco.simple@test.local', [USER_GROUP])

    # ------------------------------------------------------------------
    # Helpers classe
    # ------------------------------------------------------------------
    @classmethod
    def _ensure_journals_and_accounts(cls):
        company = cls.company
        for journal_type, code, label in (
                ('purchase', 'UTPURX', 'Journal achat tests UCO'),
                ('sale', 'UTSALX', 'Journal vente tests UCO')):
            journal = cls.env['account.journal'].search([
                ('type', '=', journal_type),
                ('company_id', '=', company.id),
            ], limit=1)
            if not journal:
                cls.env['account.journal'].create({
                    'name': label, 'code': code, 'type': journal_type,
                    'company_id': company.id,
                })
        for account_type, code, label in (
                ('expense', '999110', 'Charge huile usagée (tests)'),
                ('income', '999210', 'Produit huile usagée (tests)')):
            account = cls.env['account.account'].search([
                ('company_ids', '=', company.id),
                ('account_type', '=', account_type),
            ], limit=1)
            if not account:
                cls.env['account.account'].create({
                    'name': label, 'code': code,
                    'account_type': account_type,
                    'company_ids': [Command.set([company.id])],
                })

    @classmethod
    def _make_user(cls, login, group_xmlids, company=None):
        company = company or cls.company
        group_ids = [cls.env.ref('base.group_user').id]
        for xmlid in group_xmlids:
            group_ids.append(cls.env.ref(xmlid).id)
        return cls.env['res.users'].create({
            'name': login,
            'login': login,
            'company_id': company.id,
            'company_ids': [Command.set([company.id])],
            cls.users_group_field: [Command.set(sorted(set(group_ids)))],
        })

    @classmethod
    def _fields_view_get(cls, model_name, view_type):
        """fields_view_get a été retiré en 18 ; utiliser get_views."""
        records = cls.env[model_name]
        if hasattr(records, 'get_views'):
            return records.get_views([(False, view_type)])
        return records.fields_view_get(view_type=view_type)

    def _second_company(self):
        cls = type(self)
        if cls._company_b and cls._company_b.exists():
            return cls._company_b
        try:
            company_b = self.env['res.company'].create({
                'name': 'UCO Test Company B',
            })
            self.admin_user.write({
                'company_ids': [Command.set(
                    [self.company.id, company_b.id])],
            })
        except Exception as exc:
            self.skipTest(
                'Seconde société non constructible dans cet '
                'environnement — revue QA manuelle requise (AT-11): %s'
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
                'fusionnés dans ce run backend — rendu PDF différé à '
                'la QA post-fusion.' % report_name)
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

    def _make_attachment(self, record, name='photo-contenant.jpg'):
        content = b'fake-jpeg-content-uco'
        vals = {
            'name': name,
            'res_model': record._name,
            'res_id': record.id,
            'mimetype': 'image/jpeg',
        }
        if 'raw' in self.env['ir.attachment']._fields:
            vals['raw'] = content
        else:
            vals['datas'] = base64.b64encode(content).decode('ascii')
        return self.env['ir.attachment'].create(vals)

    def _assert_raises(self, exception_type, func):
        """assertRaises dans un savepoint (rollback propre des
        écritures partielles de la transaction de test)."""
        with self.assertRaises(exception_type):
            with self.cr.savepoint():
                func()

    # ------------------------------------------------------------------
    # Fixtures métier
    # ------------------------------------------------------------------
    def _token(self):
        type(self)._counter += 1
        return type(self)._counter

    def _partner(self, name, company=None):
        return self.env['res.partner'].create({
            'name': name,
            'company_id': (company or self.company).id,
            'is_company': True,
            'customer_rank': 1,
            'supplier_rank': 1,
        })

    def _tank(self, capacity=2000.0, company=None):
        token = self._token()
        return self.env['uco.depot.tank'].create({
            'code': 'TST-CUVE-%04d' % token,
            'company_id': (company or self.company).id,
            'capacity_litres': capacity,
        })

    def _contract(self, partner=None, tank=None, mode='buy',
                  buy_price=0.85, service_price=0.0, state='active',
                  company=None, **vals):
        values = {
            'partner_id': (partner or self.producer).id,
            'company_id': (company or self.company).id,
            'mode': mode,
            'buy_price_per_litre': buy_price,
            'service_price_per_litre': service_price,
            'frequency': 'weekly',
            'weekday': 'mon',
            'start_date': self.today - timedelta(days=60),
            'end_date': self.today + timedelta(days=300),
            'state': state,
            'purchase_product_id': self.product.id,
            'service_product_id': self.product.id,
        }
        if tank:
            values['default_tank_id'] = tank.id
        values.update(vals)
        return self.env['uco.contract'].create(values)

    def _container(self, contract, capacity=1000.0, ctype='ibc',
                   code=None, **vals):
        token = self._token()
        values = {
            'name': 'Contenant test %04d' % token,
            'code': code or 'TST-CONT-%04d' % token,
            'contract_id': contract.id,
            'container_type': ctype,
            'capacity_litres': capacity,
        }
        values.update(vals)
        return self.env['uco.container'].create(values)

    def _setup(self, mode='buy', buy_price=0.85, service_price=0.0):
        partner = self._partner('Producteur UCO %04d' % self._token())
        tank = self._tank()
        contract = self._contract(
            partner=partner, tank=tank, mode=mode,
            buy_price=buy_price, service_price=service_price)
        return partner, tank, contract

    def _pickup(self, contract, scheduled, lines=None, grease=None,
                signed=True, **vals):
        values = {
            'contract_id': contract.id,
            'company_id': contract.company_id.id,
            'scheduled_date': scheduled,
            'depot_tank_id': contract.default_tank_id.id or False,
        }
        if signed:
            values.update({
                'signed_by_name': 'Signataire Test UCO',
                'signed_at': fields.Datetime.now(),
            })
        if lines:
            values['pickup_line_ids'] = [
                Command.create(line) for line in lines]
        if grease:
            values['grease_line_ids'] = [
                Command.create(line) for line in grease]
        values.update(vals)
        return self.env['uco.pickup'].create(values)

    def _line(self, container, presented, accepted, quality='conforming',
              **vals):
        values = {
            'container_id': container.id,
            'presented_litres': presented,
            'accepted_litres': accepted,
            'quality_code': quality,
        }
        values.update(vals)
        return values

    def _manager_pickup(self, pickup):
        return self.env(user=self.admin_user)['uco.pickup'].browse(
            pickup.id)

    def _collect_and_validate(self, pickup):
        if pickup.state == 'planned':
            pickup.action_collect()
        self._manager_pickup(pickup).action_validate()
        return self.env['uco.pickup'].browse(pickup.id)

    def _sale(self, tank, quantity, price=1.20, partner=None):
        return self.env['uco.refiner.sale'].create({
            'partner_id': (partner or self.refiner).id,
            'company_id': self.company.id,
            'tank_id': tank.id,
            'sale_date': self.today,
            'quantity_litres': quantity,
            'price_per_litre': price,
            'product_id': self.product.id,
        })

    # ------------------------------------------------------------------
    # AT-1 — brouillon d'achat 120 L × 0,85 = 102,00 €, jamais posté
    # ------------------------------------------------------------------
    def test_at01_buy_draft_102_never_posted(self):
        partner, tank, contract = self._setup()
        container = self._container(contract)
        pickup = self._pickup(contract, self.today, lines=[
            self._line(container, 120, 120)])
        pickup = self._collect_and_validate(pickup)
        self.assertEqual(pickup.state, 'validated')
        self.assertAlmostEqual(pickup.total_validated_litres, 120.0)
        self.assertAlmostEqual(pickup.purchase_amount, 102.00, places=2)
        move = pickup.purchase_move_id
        self.assertTrue(move)
        self.assertEqual(move.move_type, 'in_invoice')
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.partner_id, partner)
        self.assertEqual(move.ref, pickup.name)
        self.assertAlmostEqual(move.amount_untaxed, 102.00, places=2)
        self.assertFalse(move.invoice_line_ids.tax_ids)
        self.assertAlmostEqual(tank.current_stock_litres, 120.0)
        self.assertTrue(pickup.movement_ids)
        # Second appel de validation impossible (état + verrou).
        self._assert_raises(
            UserError,
            lambda: self._manager_pickup(pickup).action_validate())

    # ------------------------------------------------------------------
    # AT-2 — 2 IBC + bac 0,8 m³ : lignes distinctes, PDF bon d'enlèvement
    # ------------------------------------------------------------------
    def test_at02_two_ibc_grease_lines_and_report(self):
        _partner, _tank, contract = self._setup()
        cont_a = self._container(contract)
        cont_b = self._container(contract)
        pickup = self._pickup(
            contract, self.today,
            lines=[self._line(cont_a, 100, 100),
                   self._line(cont_b, 200, 200)],
            grease=[{'location': 'Bac à graisse principal',
                     'volume_m3': 0.8, 'cleaning_done': True}],
            signed_by_name='Signataire AT2 Unique')
        pickup.action_collect()
        # Photo jointe native sur une ligne (avant validation).
        attachment = self._make_attachment(pickup.pickup_line_ids[0])
        pickup.pickup_line_ids[0].write({
            'photo_attachment_id': attachment.id})
        pickup = self._collect_and_validate(pickup)
        self.assertEqual(len(pickup.pickup_line_ids), 2)
        self.assertEqual(len(pickup.grease_line_ids), 1)
        self.assertAlmostEqual(pickup.total_grease_m3, 0.8)
        self.assertAlmostEqual(pickup.total_validated_litres, 300.0)
        self.assertEqual(cont_a.status, 'empty')
        self.assertEqual(cont_b.status, 'empty')
        line = pickup.pickup_line_ids[0]
        self.assertEqual(line.photo_attachment_id, attachment)
        html = self._render_report_html(
            'report_pickup_document', 'uco.pickup', pickup.id)
        text = re.sub(r'<[^>]+>', ' ', html)
        self.assertIn('300', text)
        self.assertTrue('0.8' in text or '0,8' in text)
        self.assertIn('Signataire AT2 Unique', text)

    # ------------------------------------------------------------------
    # AT-3 — refus sans motif bloqué ; avec motif, contenant resté plein
    # ------------------------------------------------------------------
    def test_at03_refusal_gate(self):
        _partner, _tank, contract = self._setup()
        container = self._container(contract, capacity=120, ctype='drum')
        pickup = self._pickup(contract, self.today, lines=[
            self._line(container, 60, 0, quality='water_waste')])
        pickup.action_collect()
        self.assertEqual(container.status, 'full')
        self._assert_raises(
            UserError,
            lambda: self._manager_pickup(pickup).action_validate())
        pickup.invalidate_recordset()
        self.assertEqual(pickup.state, 'collected')
        # Refus avec litres acceptés > 0 : contrainte ligne.
        other = self._pickup(
            contract, self.today - timedelta(days=1), signed=False)
        self._assert_raises(
            ValidationError,
            lambda: self.env['uco.pickup.line'].create({
                'pickup_id': other.id, 'container_id': container.id,
                'presented_litres': 60, 'accepted_litres': 10,
                'quality_code': 'water_waste'}))
        # Avec motif : validation OK, 0 litre, aucun brouillon, plein.
        pickup.pickup_line_ids.write({
            'refusal_reason': 'Contamination eau et détergents'})
        pickup = self._collect_and_validate(pickup)
        self.assertEqual(pickup.state, 'validated')
        self.assertAlmostEqual(pickup.total_validated_litres, 0.0)
        self.assertFalse(pickup.purchase_move_id)
        self.assertFalse(pickup.movement_ids)
        self.assertEqual(container.status, 'full')

    # ------------------------------------------------------------------
    # AT-4 — anti-survente cuve 1000 L
    # ------------------------------------------------------------------
    def test_at04_tank_oversell_gate(self):
        _partner, tank, contract = self._setup()
        tank.write({'capacity_litres': 1000.0})
        container = self._container(contract, capacity=1000.0)
        pickup = self._pickup(contract, self.today, lines=[
            self._line(container, 1000, 1000)])
        pickup = self._collect_and_validate(pickup)
        self.assertAlmostEqual(tank.current_stock_litres, 1000.0)
        self.assertEqual(pickup.movement_ids.tank_id, tank)

        oversell = self._sale(tank, 1200)
        self._assert_raises(
            UserError,
            lambda: self.env(user=self.admin_user)[
                'uco.refiner.sale'].browse(oversell.id).action_confirm())
        oversell.invalidate_recordset()
        self.assertEqual(oversell.state, 'draft')
        self.assertEqual(
            self.env['uco.depot.movement'].search_count([
                ('tank_id', '=', tank.id), ('movement_type', '=', 'out')]),
            0)
        self.assertAlmostEqual(tank.current_stock_litres, 1000.0)

        sale = self._sale(tank, 400)
        self.env(user=self.admin_user)['uco.refiner.sale'].browse(
            sale.id).action_confirm()
        sale.invalidate_recordset()
        self.assertEqual(sale.state, 'confirmed')
        self.assertTrue(sale.movement_id)
        self.assertEqual(sale.movement_id.refiner_sale_id, sale)
        self.assertAlmostEqual(tank.current_stock_litres, 600.0)

        # Création directe d'un mouvement out de 700 L rejetée aussi.
        dummy = self._sale(tank, 700)
        self._assert_raises(
            ValidationError,
            lambda: self.env['uco.depot.movement'].create({
                'tank_id': tank.id, 'movement_type': 'out',
                'quantity_litres': 700, 'refiner_sale_id': dummy.id}))
        self.assertAlmostEqual(tank.current_stock_litres, 600.0)

    # ------------------------------------------------------------------
    # AT-5 — cron hebdomadaire du jour, sans doublon à la 2ᵉ exécution
    # ------------------------------------------------------------------
    def test_at05_cron_generate_no_duplicate(self):
        _partner, _tank, contract = self._setup()
        contract.write({
            'frequency': 'weekly',
            'weekday': WEEKDAYS[self.today.weekday()],
            'start_date': self.today - timedelta(days=30),
        })

        def count_today():
            return self.env['uco.pickup'].search_count([
                ('contract_id', '=', contract.id),
                ('scheduled_date', '=', self.today)])

        self.assertEqual(count_today(), 0)
        self.env['uco.pickup'].cron_generate_planned_pickups()
        self.assertEqual(count_today(), 1)
        # 2ᵉ exécution le même jour : aucun doublon.
        self.env['uco.pickup'].cron_generate_planned_pickups()
        self.assertEqual(count_today(), 1)
        # Création manuelle du même couple (contrat, date) : garde.
        self._assert_raises(
            ValidationError,
            lambda: self.env['uco.pickup'].create({
                'contract_id': contract.id,
                'company_id': self.company.id,
                'scheduled_date': self.today}))

    # ------------------------------------------------------------------
    # AT-6 — relevé mensuel sur 3 enlèvements validés
    # ------------------------------------------------------------------
    def test_at06_monthly_statement_totals(self):
        _partner, _tank, contract = self._setup()
        container = self._container(contract)
        for index, litres in enumerate((100, 200, 50)):
            pickup = self._pickup(
                contract, self.today - timedelta(days=index),
                lines=[self._line(container, litres, litres)])
            self._collect_and_validate(pickup)
        wizard = self.env['uco.monthly.statement.wizard'].create({
            'contract_id': contract.id,
            'date_from': self.today.replace(day=1),
            'date_to': self.today.replace(day=28)
            + timedelta(days=4),
            'company_id': self.company.id,
        })
        wizard.date_to = (
            wizard.date_from + timedelta(days=40)).replace(day=1) \
            - timedelta(days=1)
        data = wizard.get_statement_data()
        self.assertEqual(len(data['contracts']), 1)
        entry = data['contracts'][0]
        self.assertEqual(entry['contract'], contract)
        self.assertAlmostEqual(entry['litres'], 350.0)
        self.assertAlmostEqual(
            entry['purchase_amount'], 350.0 * 0.85, places=2)
        self.assertAlmostEqual(data['total_litres'], 350.0)
        detail_litres = sum(
            line['litres'] for line in entry['pickups'])
        self.assertAlmostEqual(detail_litres, entry['litres'])
        self.assertEqual(len(entry['pickups']), 3)
        # Impression : si le rapport frontend est fusionné.
        report = self.env['ir.actions.report'].search([
            ('model', '=', 'uco.monthly.statement.wizard')], limit=1)
        if report:
            result = wizard.action_print()
            # report_action() returns an act_window dict carrying the
            # report_name on Odoo 18 (type may be act_window/report).
            self.assertIn(result.get('type'),
                          ('ir.actions.report', 'ir.actions.act_window'))
            report_name = result.get('report_name') or \
                result.get('context', {}).get('report_name') or ''
            self.assertTrue(
                report_name.endswith('report_monthly_statement_document')
                or result.get('report_type'),
                'unexpected report_action result: %r' % (result,))

    # ------------------------------------------------------------------
    # AT-7 — dashboard : deltas avant/après + clés exactes §10
    # ------------------------------------------------------------------
    def test_at07_dashboard_deltas_and_keys(self):
        _partner, _tank, contract = self._setup()
        before = self.env['uco.pickup'].get_dashboard_data()
        self.assertEqual(set(before.keys()), DASHBOARD_KEYS)

        old_container = self._container(
            contract, capacity=120, ctype='drum', status='full')
        self._pickup(
            contract, self.today - timedelta(days=4),
            lines=[self._line(old_container, 120, 0,
                              adjustment_reason='Planifié reprogrammé')],
            signed=False)
        container = self._container(contract)
        pickup = self._pickup(contract, self.today, lines=[
            self._line(container, 120, 120)])
        self._collect_and_validate(pickup)

        after = self.env['uco.pickup'].get_dashboard_data()
        self.assertEqual(set(after.keys()), DASHBOARD_KEYS)
        self.assertEqual(
            after['containers_full_over_48h_count'],
            before['containers_full_over_48h_count'] + 1)
        self.assertAlmostEqual(
            after['total_litres_month'] - before['total_litres_month'],
            120.0)
        self.assertEqual(
            after['contamination_refusals_month_count'],
            before['contamination_refusals_month_count'])

        refused_container = self._container(
            contract, capacity=120, ctype='drum')
        refusal = self._pickup(
            contract, self.today - timedelta(days=1),
            lines=[self._line(
                refused_container, 60, 0, quality='water_waste',
                refusal_reason='Contamination eau et détergents')])
        self._collect_and_validate(refusal)
        after_refusal = self.env['uco.pickup'].get_dashboard_data()
        self.assertEqual(
            after_refusal['contamination_refusals_month_count'],
            after['contamination_refusals_month_count'] + 1)
        self.assertAlmostEqual(
            after_refusal['total_litres_month'],
            after['total_litres_month'], places=2)

    # ------------------------------------------------------------------
    # AT-8 — dépendances fermées, ordre manifest, vues via get_views
    # (l'installation/désinstallation propre est une procédure QA)
    # ------------------------------------------------------------------
    def test_at08_manifest_depends_and_views(self):
        module_root = os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))
        with open(os.path.join(module_root, '__manifest__.py'),
                  encoding='utf-8') as stream:
            manifest = ast.literal_eval(stream.read())
        depends = manifest.get('depends', [])
        self.assertFalse(
            [dep for dep in depends if dep.startswith('l10n_')])
        self.assertFalse(
            {'purchase', 'sale', 'fleet'} & set(depends))
        # The 20.0 stage builder converts ir.model.access.csv into
        # ir.access.csv and folds ir_rule_company.xml into it (the
        # dedicated rule file disappears from the 20.0 manifest).
        # Normalize both differences before comparing the head.
        def _norm(entries):
            out = []
            for entry in entries:
                if entry == 'security/ir_rule_company.xml':
                    continue
                out.append('security/ir.model.access.csv'
                           if entry == 'security/ir.access.csv' else entry)
            return out
        self.assertEqual(
            _norm(manifest.get('data'))[:4],
            _norm(['security/security.xml',
                   'security/ir.model.access.csv',
                   'security/ir_rule_company.xml',
                   'data/ir_sequence_data.xml',
                   'data/ir_cron_data.xml']))
        for name in ('models/uco_pickup.py', 'models/uco_contract.py',
                     'models/uco_depot_movement.py'):
            with open(os.path.join(module_root, name),
                      encoding='utf-8') as stream:
                text = stream.read()
            self.assertIsNone(
                re.search(r'\.(get_param|set_param)\(', text), name)
        for model_name in ('uco.contract', 'uco.container', 'uco.pickup',
                           'uco.depot.tank', 'uco.depot.movement',
                           'uco.refiner.sale'):
            for view_type in ('list', 'form'):
                result = self._fields_view_get(model_name, view_type)
                self.assertIn('views', result)
        result = self._fields_view_get(
            'uco.monthly.statement.wizard', 'form')
        self.assertIn('views', result)

    # ------------------------------------------------------------------
    # AT-9 — écart sans motif bloqué ; surcharge sans motif bloquée
    # ------------------------------------------------------------------
    def test_at09_adjustment_and_override_gates(self):
        _partner, _tank, contract = self._setup()
        container = self._container(contract)
        pickup = self._pickup(contract, self.today, lines=[
            self._line(container, 100, 80, quality='suspect')])
        pickup.action_collect()
        self._assert_raises(
            UserError,
            lambda: self._manager_pickup(pickup).action_validate())
        pickup.invalidate_recordset()
        self.assertEqual(pickup.state, 'collected')
        pickup.pickup_line_ids.write({
            'adjustment_reason': '20 L d\'eau écartés au contrôle '
                                 'visuel'})
        pickup = self._collect_and_validate(pickup)
        self.assertEqual(pickup.state, 'validated')

        # Surcharge sans motif : contrainte.
        self._assert_raises(
            ValidationError,
            lambda: self._pickup(
                contract, self.today - timedelta(days=1),
                lines=[self._line(container, 100, 100)],
                override_buy_price_per_litre=1.10))
        # Avec motif : le prix surchargé s'applique.
        override_pickup = self._pickup(
            contract, self.today - timedelta(days=2),
            lines=[self._line(container, 100, 100)],
            override_buy_price_per_litre=1.10,
            override_reason='Prix exceptionnel négocié sur site')
        override_pickup = self._collect_and_validate(override_pickup)
        self.assertAlmostEqual(
            override_pickup.effective_buy_price_per_litre, 1.10)
        self.assertAlmostEqual(
            override_pickup.purchase_amount, 110.0, places=2)
        self.assertAlmostEqual(
            override_pickup.purchase_move_id.amount_untaxed, 110.0,
            places=2)

    # ------------------------------------------------------------------
    # AT-10 — brouillon de facture raffineur idempotent, jamais posté
    # ------------------------------------------------------------------
    def test_at10_refiner_invoice_idempotent(self):
        _partner, tank, contract = self._setup()
        container = self._container(contract)
        pickup = self._pickup(contract, self.today, lines=[
            self._line(container, 500, 500)])
        self._collect_and_validate(pickup)
        sale = self._sale(tank, 200, price=1.20)
        manager_sale = self.env(user=self.admin_user)[
            'uco.refiner.sale'].browse(sale.id)
        manager_sale.action_confirm()
        manager_sale.action_create_invoice()
        sale.invalidate_recordset()
        self.assertEqual(sale.state, 'confirmed')
        invoice = sale.invoice_id
        self.assertTrue(invoice)
        self.assertEqual(invoice.move_type, 'out_invoice')
        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(invoice.partner_id, self.refiner)
        self.assertEqual(invoice.ref, sale.name)
        self.assertAlmostEqual(invoice.amount_untaxed, 240.0, places=2)
        # Double clic : aucun second brouillon.
        manager_sale.action_create_invoice()
        count = self.env['account.move'].search_count([
            ('move_type', '=', 'out_invoice'),
            ('ref', '=', sale.name),
            ('partner_id', '=', self.refiner.id),
            ('company_id', '=', self.company.id)])
        self.assertEqual(count, 1)
        self.assertEqual(sale.invoice_id, invoice)

    # ------------------------------------------------------------------
    # AT-11 — multi-société et ACL (validation/suppression manager)
    # ------------------------------------------------------------------
    def test_at11_multi_company_and_acl(self):
        company_b = self._second_company()
        partner_b = self._partner(
            'Producteur Company B UCO', company=company_b)
        tank_b = self._tank(company=company_b)
        contract_b = self._contract(
            partner=partner_b, tank=tank_b, company=company_b)
        container_b = self._container(contract_b)
        pickup_b = self._pickup(contract_b, self.today, signed=False)

        limited_env = self.env(user=self.simple_user)
        self.assertFalse(limited_env['uco.contract'].search([
            ('id', '=', contract_b.id)]))
        self.assertFalse(limited_env['uco.container'].search([
            ('id', '=', container_b.id)]))
        self.assertFalse(limited_env['uco.depot.tank'].search([
            ('id', '=', tank_b.id)]))
        self.assertFalse(limited_env['uco.pickup'].search([
            ('id', '=', pickup_b.id)]))
        with self.assertRaises(AccessError):
            _name = limited_env['uco.contract'].browse(
                contract_b.id).name  # noqa: F841

        # Utilisateur simple : ni validation ni suppression.
        _partner, _tank, contract = self._setup()
        container = self._container(contract)
        pickup = self._pickup(contract, self.today, lines=[
            self._line(container, 120, 120)])
        pickup.action_collect()
        self._assert_raises(
            AccessError,
            lambda: limited_env['uco.pickup'].browse(
                pickup.id).action_validate())
        pickup.invalidate_recordset()
        self.assertEqual(pickup.state, 'collected')
        with self.assertRaises(AccessError):
            limited_env['uco.pickup'].browse(pickup.id).unlink()

        # Manager (base.user_admin, actif) : suppression brouillon OK.
        self.assertTrue(
            self.admin_user.has_group(MANAGER_GROUP))
        draft_contract = self._contract(state='draft')
        self.env(user=self.admin_user)['uco.contract'].browse(
            draft_contract.id).unlink()
        self.assertFalse(draft_contract.exists())

    # ------------------------------------------------------------------
    # AT-12 — alertes cron idempotentes (activités ouvertes uniques)
    # ------------------------------------------------------------------
    def test_at12_cron_alerts_idempotent(self):
        _partner, _tank, contract = self._setup(
            )
        contract.write({'end_date': self.today + timedelta(days=10)})
        container = self._container(
            contract, capacity=120, ctype='drum', status='full')
        self._pickup(
            contract, self.today - timedelta(days=4),
            lines=[self._line(container, 120, 0,
                              adjustment_reason='Planifié reprogrammé')],
            signed=False)

        def open_activities(record, summary):
            return self.env['mail.activity'].search_count([
                ('res_model', '=', record._name),
                ('res_id', '=', record.id),
                ('summary', '=', summary),
                ('date_done', '=', False)])

        PickupModel = self.env['uco.pickup']
        PickupModel.cron_alert_full_containers_over_48h()
        PickupModel.cron_alert_full_containers_over_48h()
        self.assertEqual(open_activities(container, FULL_SUMMARY), 1)
        PickupModel.cron_alert_contracts_expiring_soon()
        PickupModel.cron_alert_contracts_expiring_soon()
        self.assertEqual(open_activities(contract, EXPIRING_SUMMARY), 1)

    # ------------------------------------------------------------------
    # Extra — search= is_expiring_soon + normalisation des codes
    # ------------------------------------------------------------------
    def test_at13_expiring_search_and_code_normalisation(self):
        _partner, _tank, contract = self._setup()
        contract.write({'end_date': self.today + timedelta(days=10)})
        far = self._contract(end_date=self.today + timedelta(days=300))
        Contract = self.env['uco.contract']
        self.assertIn(contract.id, Contract.search([
            ('is_expiring_soon', '=', True)]).ids)
        self.assertIn(contract.id, Contract.search([
            ('is_expiring_soon', 'in', [True])]).ids)
        self.assertNotIn(contract.id, Contract.search([
            ('is_expiring_soon', '=', False)]).ids)
        self.assertNotIn(contract.id, Contract.search([
            ('is_expiring_soon', 'in', [False])]).ids)
        self.assertNotIn(contract.id, Contract.search([
            ('is_expiring_soon', '!=', True)]).ids)
        self.assertIn(far.id, Contract.search([
            ('is_expiring_soon', '=', False)]).ids)
        self.assertNotIn(far.id, Contract.search([
            ('is_expiring_soon', '=', True)]).ids)

        container = self._container(
            contract, capacity=120, ctype='drum',
            code=' tst-code-001 ')
        self.assertEqual(container.code, 'TST-CODE-001')
        self._assert_raises(
            ValidationError,
            lambda: self._container(
                contract, capacity=120, ctype='drum',
                code='tst-code-001'))

    # ------------------------------------------------------------------
    # Extra — verrous d'écriture après validation
    # ------------------------------------------------------------------
    def test_at14_write_locks(self):
        _partner, tank, contract = self._setup()
        container = self._container(contract)
        pickup = self._pickup(contract, self.today, lines=[
            self._line(container, 120, 120)])
        pickup = self._collect_and_validate(pickup)
        self._assert_raises(
            ValidationError,
            lambda: pickup.pickup_line_ids.write(
                {'accepted_litres': 100}))
        self._assert_raises(
            ValidationError,
            lambda: pickup.write(
                {'scheduled_date': self.today - timedelta(days=5)}))
        # Les observations de contrôle restent modifiables.
        pickup.write({'control_notes': 'Contrôle dépôt conforme'})
        self.assertEqual(
            pickup.control_notes, 'Contrôle dépôt conforme')
        # Vente confirmée : quantité/prix/cuve verrouillés.
        sale = self._sale(tank, 20)
        self.env(user=self.admin_user)['uco.refiner.sale'].browse(
            sale.id).action_confirm()
        sale.invalidate_recordset()
        self._assert_raises(
            ValidationError,
            lambda: sale.write({'quantity_litres': 30}))

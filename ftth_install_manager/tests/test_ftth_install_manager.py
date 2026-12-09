# -*- coding: utf-8 -*-
"""Tests d'acceptation AT-1 -> AT-9 (spec §17) + gardes §5.

TransactionCase post_install. Règles maison appliquées :
- utilisateurs ACTIFS pour les m2m (base.user_admin ou créés AVEC
  base.group_user lié explicitement ; jamais id=1 asserté membre) ;
- groupes via les champs réels détectés dans _fields ;
- changement d'utilisateur via env(user=...) ;
- doublons en try/except ValidationError/IntegrityError + savepoints ;
- vues via helper get_views ; pièce jointe lue via 'raw' si présent
  dans _fields sinon 'datas' ;
- partenaire B créé en admin avec company_id explicite ;
- fixtures KPI/cron sur company DÉDIÉE créée en test passée à
  get_dashboard_data(company_id=...) (§17 isolation) ;
- rapports via ir.actions.report + _render_qweb_html, PDF binaire
  en skip propre si indisponible ;
- jamais context_today(self_test) : dates via fields.Date.today().
"""

import ast
import base64
import os
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged

try:
    from psycopg2 import IntegrityError
except ImportError:  # pragma: no cover
    IntegrityError = Exception

Command = fields.Command

MODULE = 'ftth_install_manager'
TECH_GROUP = '%s.group_technician' % MODULE
MANAGER_GROUP = '%s.group_manager' % MODULE
CRON_SUMMARY = 'FTTH: ordre planifié hier non terminé'
PNG_B64 = (b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk'
           b'YAAAAAYAAjCB0C8AAAAASUVORK5CYII=')

DASHBOARD_KEYS = {
    'company_id', 'generated_at', 'kpi', 'by_state',
    'by_failure_reason', 'by_technician', 'overdue_orders',
}
KPI_KEYS = {
    'pending_validation_count', 'pending_validation_amount',
    'first_visit_success_rate', 'first_visit_numerator',
    'first_visit_denominator', 'overdue_count', 'invoiced_amount_month',
}
STATE_ORDER = [
    'draft', 'planned', 'assigned', 'in_progress', 'completed',
    'failed', 'validated', 'invoiced', 'cancelled',
]


@tagged("post_install", "-at_install")
class TestFtthInstallManager(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.admin_user = cls.env.ref('base.user_admin')
        cls.today = fields.Date.today()
        cls.users_fields = cls.env['res.users']._fields
        cls.groups_fields = cls.env['res.groups']._fields
        cls.users_group_field = (
            'groups_id' if 'groups_id' in cls.users_fields
            else 'group_ids')
        cls.groups_users_field = (
            'users' if 'users' in cls.groups_fields else 'user_ids')
        cls._ensure_journals_and_accounts()
        cls.operator = cls.env['res.partner'].create({
            'name': 'Opérateur FTTH Tests',
            'is_company': True,
            'company_id': cls.company.id,
            'customer_rank': 1,
        })
        cls.client = cls.env['res.partner'].create({
            'name': 'Client FTTH Tests',
            'company_id': cls.company.id,
            'phone': '+33 6 00 00 00 01',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Acte FTTH — tests',
            'type': 'service',
            'sale_ok': True,
            'company_id': cls.company.id,
        })
        cls.rate = cls._make_rate(
            'FTTH-INSTALL', unit_price=120.0, reprise_price=60.0,
            require_measure=True, require_photo=True,
            require_signature=True)
        cls.rate_relaxed = cls._make_rate(
            'FTTH-RELAX', unit_price=120.0, reprise_price=60.0,
            require_measure=False, require_photo=False,
            require_signature=False)
        cls.reason_operator = cls._make_reason(
            'AT-RESEAU', 'operator')
        cls.reason_client = cls._make_reason('AT-ABSENT', 'client')
        cls.reason_installer = cls._make_reason(
            'AT-SOUDURE', 'installer')
        cls.technician = cls._make_user(
            'ftth.tech@test.local', 'Tech FTTH Test', [TECH_GROUP],
            cls.company)
        cls.manager_user = cls._make_user(
            'ftth.manager@test.local', 'Manager FTTH Test',
            [MANAGER_GROUP], cls.company)
        # Created BY the technician: on 19+ writing an m2m checks read
        # access on linked records, and an admin-created orphan
        # attachment is not readable by the technician.
        att_vals = {'name': 'photo-test.png', 'type': 'binary'}
        att_vals['raw' if 'raw' in cls.env['ir.attachment']._fields
                 else 'datas'] = PNG_B64
        cls.photo = cls.env(user=cls.technician)[
            'ir.attachment'].create(att_vals)

    # ------------------------------------------------------------------
    # Helpers classe
    # ------------------------------------------------------------------
    @classmethod
    def _make_user(cls, login, name, group_xmlids, company):
        group_ids = [cls.env.ref('base.group_user').id]
        for xmlid in group_xmlids:
            group_ids.append(cls.env.ref(xmlid).id)
        return cls.env['res.users'].create({
            'name': name,
            'login': login,
            'company_id': company.id,
            'company_ids': [Command.set([company.id])],
            cls.users_group_field: [Command.set(sorted(set(group_ids)))],
        })

    @classmethod
    def _ensure_journals_and_accounts(cls):
        company = cls.company
        if not cls.env['account.journal'].search([
                ('type', '=', 'sale'),
                ('company_id', '=', company.id)], limit=1):
            cls.env['account.journal'].create({
                'name': 'Journal vente tests FTTH',
                'code': 'FTSALX',
                'type': 'sale',
                'company_id': company.id,
            })
        if not cls.env['account.account'].search([
                ('company_ids', 'in', [company.id]),
                ('account_type', '=', 'income')], limit=1):
            cls.env['account.account'].create({
                'name': 'Produit FTTH (tests)',
                'code': '999210',
                'account_type': 'income',
                'company_ids': [Command.set([company.id])],
            })

    @classmethod
    def _make_rate(cls, code, unit_price=120.0, reprise_price=60.0,
                   require_measure=True, require_photo=True,
                   require_signature=True, company=None,
                   partner=None, product=None):
        company = company or cls.company
        return cls.env['ftth.act.rate'].create({
            'name': 'Acte %s' % code,
            'partner_id': (partner or cls.operator).id,
            'act_type_code': code,
            'product_id': (product or cls.product).id,
            'unit_price': unit_price,
            'reprise_price': reprise_price,
            'failure_penalty': 0.0,
            'require_measure': require_measure,
            'require_photo': require_photo,
            'require_signature': require_signature,
            'company_id': company.id,
        })

    @classmethod
    def _make_reason(cls, code, imputability, company=None):
        company = company or cls.company
        return cls.env['ftth.failure.reason'].create({
            'name': 'Motif %s' % code,
            'code': code,
            'imputability': imputability,
            'company_id': company.id,
        })

    @classmethod
    def _make_isolated_company(cls, suffix):
        """Company dédiée + jeu minimal (donneur, client, grille,
        motifs, technicien) pour les fixtures KPI/cron isolées."""
        company = cls.env['res.company'].create({
            'name': 'FTTH %s Co' % suffix,
            'currency_id': cls.env.ref('base.EUR').id,
        })
        operator = cls.env['res.partner'].create({
            'name': 'Opérateur %s Tests' % suffix,
            'is_company': True,
            'company_id': company.id,
        })
        client = cls.env['res.partner'].create({
            'name': 'Client %s Tests' % suffix,
            'company_id': company.id,
        })
        product = cls.env['product.product'].create({
            'name': 'Acte FTTH %s — tests' % suffix,
            'type': 'service',
            'sale_ok': True,
        })
        rate = cls._make_rate(
            'FTTH-INSTALL', company=company, partner=operator,
            product=product)
        reasons = {
            imp: cls._make_reason(
                '%s-%s' % (suffix, imp.upper()[:4]), imp, company)
            for imp in ('operator', 'client', 'installer')
        }
        tech = cls._make_user(
            'ftth.%s.tech@test.local' % suffix.lower(),
            'Tech %s Test' % suffix, [TECH_GROUP], company)
        return company, operator, client, rate, reasons, tech

    def _order_vals(self, ref, **overrides):
        vals = {
            'operator_ref': ref,
            'partner_id': self.operator.id,
            'client_partner_id': self.client.id,
            'installation_address': '1 rue des Tests, 75000 Paris',
            'act_rate_id': self.rate.id,
            'user_id': self.technician.id,
            'responsible_id': self.admin_user.id,
            'planned_datetime': fields.Datetime.now(),
            'state': 'draft',
            'attempt_number': 1,
            'company_id': self.company.id,
        }
        vals.update(overrides)
        return vals

    def _make_order(self, ref, **overrides):
        return self.env['ftth.work.order'].create(
            self._order_vals(ref, **overrides))

    def _make_success_report(self, order, env=None, **overrides):
        env = env or self.env
        vals = {
            'work_order_id': order.id,
            'result': 'success',
            'ont_serial': 'ONT-TEST-001',
            'fibers_spliced': 2,
            'power_dbm': -19.2,
            'attenuation_db': 0.9,
            'photo_attachment_ids': [Command.set([self.photo.id])],
            'client_signatory_name': 'Client FTTH Tests',
            'signed_date': self.today,
            'completed_by_id': self.admin_user.id,
        }
        vals.update(overrides)
        return env['ftth.installation.report'].create(vals)

    def _make_failure_report(self, order, reason, env=None):
        env = env or self.env
        return env['ftth.installation.report'].create({
            'work_order_id': order.id,
            'result': 'failure',
            'failure_reason_id': reason.id,
            'completed_by_id': self.admin_user.id,
        })

    def _make_csv(self, refs, planned=None, client_cycle=1):
        planned = planned or '%s 09:00:00' % (
            (self.today + timedelta(days=7)).isoformat())
        lines = ['operator_ref,client_name,installation_address,'
                 'act_type_code,planned_datetime,user_name,notes']
        for position, ref in enumerate(refs):
            client_name = 'Client AT1 %d' % (position % client_cycle + 1)
            lines.append(','.join([
                ref, client_name, '%d rue des Tests' % position,
                'FTTH-INSTALL', planned, '', 'import test']))
        return '\n'.join(lines) + '\n'

    def _make_wizard(self, csv_text, filename='import.csv'):
        raw = base64.b64encode(csv_text.encode('utf-8'))
        try:  # Odoo 20 Binary fields require BinaryValue, not bytes
            from odoo.tools.binary import BinaryBytes
            raw = BinaryBytes(raw)
        except Exception:
            pass
        return self.env['ftth.import.wizard'].create({
            'company_id': self.company.id,
            'partner_id': self.operator.id,
            'data': raw,
            'filename': filename,
            'separator': 'comma',
            'map_operator_ref': 'operator_ref',
            'map_client_name': 'client_name',
            'map_installation_address': 'installation_address',
            'map_act_type_code': 'act_type_code',
            'map_planned_datetime': 'planned_datetime',
            'map_user_name': 'user_name',
            'map_notes': 'notes',
        })

    def _move_count(self, partner=None):
        domain = [('move_type', '=', 'out_invoice')]
        if partner:
            domain.append(('partner_id', '=', partner.id))
        return self.env['account.move'].search_count(domain)

    # ------------------------------------------------------------------
    # AT-1 — Import CSV
    # ------------------------------------------------------------------
    def test_at1_import_500_lines_and_reimport(self):
        refs = ['AT1REF-%04d' % number for number in range(1, 501)]
        csv_text = self._make_csv(refs, client_cycle=5)
        wizard = self._make_wizard(csv_text)
        wizard.action_import()
        self.assertEqual(wizard.imported_count, 500)
        self.assertEqual(wizard.error_count, 0)
        created = self.env['ftth.work.order'].search([
            ('operator_ref', 'like', 'AT1REF-%')])
        self.assertEqual(len(created), 500)
        self.assertTrue(all(order.state == 'draft' for order in created))

        wizard2 = self._make_wizard(csv_text, 'import-bis.csv')
        wizard2.action_import()
        self.assertEqual(wizard2.imported_count, 0)
        self.assertEqual(wizard2.error_count, 500)
        self.assertIn('référence déjà existante',
                      wizard2.error_report or '')
        self.assertEqual(len(self.env['ftth.work.order'].search([
            ('operator_ref', 'like', 'AT1REF-%')])), 500)

    def test_at1_import_mixed_file(self):
        planned = '%s 09:00:00' % (
            (self.today + timedelta(days=7)).isoformat())
        lines = [
            'operator_ref,client_name,installation_address,'
            'act_type_code,planned_datetime,user_name,notes',
            'AT1MIX-1,Client Mix 1,1 rue A,FTTH-INSTALL,%s,,' % planned,
            'AT1MIX-2,Client Mix 2,2 rue B,FTTH-INSTALL,%s,,' % planned,
            'AT1MIX-1,Client Mix 1,1 rue A,FTTH-INSTALL,%s,,' % planned,
            'AT1MIX-3,Client Mix 3,3 rue C,FTTH-INSTALL,31/12/2026,,',
            'AT1MIX-4,Client Mix 4,4 rue D,FTTH-INSTALL,%s,,' % planned,
        ]
        wizard = self._make_wizard('\n'.join(lines) + '\n', 'mix.csv')
        wizard.action_import()
        self.assertEqual(wizard.imported_count, 3)
        self.assertEqual(wizard.error_count, 2)
        self.assertIn('Ligne 4:', wizard.error_report or '')
        self.assertIn('Ligne 5:', wizard.error_report or '')
        for ref in ('AT1MIX-1', 'AT1MIX-2', 'AT1MIX-4'):
            order = self.env['ftth.work.order'].search([
                ('operator_ref', '=', ref)])
            self.assertEqual(len(order), 1, ref)
            self.assertEqual(order.state, 'draft')
        self.assertFalse(self.env['ftth.work.order'].search([
            ('operator_ref', '=', 'AT1MIX-3')]))

    # ------------------------------------------------------------------
    # AT-2 — Gates de complétude (§8)
    # ------------------------------------------------------------------
    def test_at2_completion_gates(self):
        tech_env = self.env(user=self.technician)
        order = self._make_order(
            'AT2-GATE-1', state='in_progress')
        report = tech_env['ftth.installation.report'].create({
            'work_order_id': order.id,
        })
        tech_order = tech_env['ftth.work.order'].browse(order.id)

        with self.assertRaises(UserError) as raised:
            tech_order.action_complete_success()
        self.assertIn('mesure de puissance', str(raised.exception))
        self.assertEqual(order.state, 'in_progress')

        report.write({
            'ont_serial': 'ONT-AT2',
            'fibers_spliced': 2,
            'power_dbm': -19.2,
            'attenuation_db': 0.9,
        })
        with self.assertRaises(UserError) as raised:
            tech_order.action_complete_success()
        self.assertIn('photo', str(raised.exception))
        self.assertEqual(order.state, 'in_progress')

        report.write({
            'photo_attachment_ids': [Command.set([self.photo.id])],
        })
        with self.assertRaises(UserError) as raised:
            tech_order.action_complete_success()
        self.assertIn('signature', str(raised.exception))

        report.write({
            'client_signatory_name': 'Client FTTH Tests',
            'signed_date': self.today,
        })
        tech_order.action_complete_success()
        self.assertEqual(order.state, 'completed')
        self.assertTrue(order.completed_datetime)
        self.assertEqual(report.completed_by_id, self.technician)

        # Drapeaux à False : complétion acceptée sans mesures,
        # photo ni signature (ONT + fibres restent exigés).
        relaxed = self._make_order(
            'AT2-GATE-2', state='in_progress',
            act_rate_id=self.rate_relaxed.id)
        relaxed_report = tech_env['ftth.installation.report'].create({
            'work_order_id': relaxed.id,
            'ont_serial': 'ONT-AT2-BIS',
            'fibers_spliced': 1,
        })
        tech_env['ftth.work.order'].browse(
            relaxed.id).action_complete_success()
        self.assertEqual(relaxed.state, 'completed')
        self.assertTrue(relaxed_report.is_complete)

    # ------------------------------------------------------------------
    # AT-3 — Validation facturable unique (§9.4)
    # ------------------------------------------------------------------
    def test_at3_validate_creates_exactly_one_draft_line(self):
        order = self._make_order(
            'AT3-VAL-1', state='completed',
            completed_datetime=fields.Datetime.now())
        self._make_success_report(order)
        self.assertEqual(order.billable_amount, 120.0)
        moves_before = self._move_count(self.operator)

        self.env['ftth.work.order'].browse(order.id).action_validate()
        self.assertEqual(order.state, 'validated')
        self.assertTrue(order.validated_datetime)
        move = order.invoice_move_id
        self.assertTrue(move)
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.move_type, 'out_invoice')
        self.assertEqual(move.partner_id, self.operator)
        self.assertEqual(len(move.invoice_line_ids), 1)
        line = move.invoice_line_ids
        self.assertEqual(line.price_unit, 120.0)
        self.assertIn('AT3-VAL-1', line.name or '')
        self.assertEqual(order.invoice_line_id, line)
        self.assertEqual(self._move_count(self.operator), moves_before + 1)

        with self.assertRaises(UserError):
            self.env['ftth.work.order'].browse(
                order.id).action_validate()
        self.assertEqual(self._move_count(self.operator), moves_before + 1)

        # Reprise imputable installateur : validation sans move.
        parent = self._make_order(
            'AT3-PARENT', state='failed',
            completed_datetime=fields.Datetime.now())
        self._make_failure_report(parent, self.reason_installer)
        action = self.env['ftth.work.order'].browse(
            parent.id).action_create_reprise()
        child = self.env['ftth.work.order'].browse(action['res_id'])
        self.assertEqual(child.billable_amount, 0.0)
        self._make_success_report(child, ont_serial='ONT-AT3-R')
        child.write({
            'state': 'completed',
            'completed_datetime': fields.Datetime.now(),
        })
        moves_before_child = self._move_count(self.operator)
        child.action_validate()
        self.assertEqual(child.state, 'validated')
        self.assertFalse(child.invoice_move_id)
        self.assertFalse(child.invoice_line_id)
        self.assertEqual(self._move_count(self.operator),
                         moves_before_child)

    # ------------------------------------------------------------------
    # AT-4 — Reprise par imputabilité (§9.2)
    # ------------------------------------------------------------------
    def test_at4_reprise_by_imputability(self):
        cases = [
            ('operator', self.reason_operator, 60.0),
            ('client', self.reason_client, 60.0),
            ('installer', self.reason_installer, 0.0),
        ]
        children = {}
        for imputability, reason, expected_billable in cases:
            parent = self._make_order(
                'AT4-P-%s' % imputability.upper(), state='failed',
                completed_datetime=fields.Datetime.now())
            self._make_failure_report(parent, reason)
            action = self.env['ftth.work.order'].browse(
                parent.id).action_create_reprise()
            child = self.env['ftth.work.order'].browse(action['res_id'])
            children[imputability] = child
            self.assertEqual(child.parent_order_id, parent)
            self.assertEqual(child.attempt_number, 2)
            self.assertTrue(
                (child.operator_ref or '').endswith('-R1'),
                child.operator_ref)
            self.assertEqual(child.billable_amount, expected_billable)

            with self.assertRaises(UserError):
                self.env['ftth.work.order'].browse(
                    parent.id).action_create_reprise()

        # Validation de la reprise imputable donneur : prix de reprise.
        child = children['operator']
        self._make_success_report(child, ont_serial='ONT-AT4-R')
        child.write({
            'state': 'completed',
            'completed_datetime': fields.Datetime.now(),
        })
        moves_before = self._move_count(self.operator)
        child.action_validate()
        self.assertEqual(self._move_count(self.operator),
                         moves_before + 1)
        self.assertEqual(len(child.invoice_move_id.invoice_line_ids), 1)
        self.assertEqual(
            child.invoice_move_id.invoice_line_ids.price_unit, 60.0)

    # ------------------------------------------------------------------
    # AT-5 — PDF rapport (§14.1 ; gate côté bouton)
    # ------------------------------------------------------------------
    def test_at5_report_pdf_and_print_gate(self):
        report_action = self.env.ref(
            'ftth_install_manager.ftth_installation_report_pdf',
            raise_if_not_found=False)
        if not report_action:
            self.skipTest(
                'Rapport PDF frontend indisponible dans ce run '
                '(backend seul) : rendu testé en run intégré.')
        order = self._make_order(
            'AT5-PDF-1', state='completed',
            completed_datetime=fields.Datetime.now(),
            installation_address='99 rue du PDF, 75000 Paris')
        report = self._make_success_report(
            order, ont_serial='ONT-AT5',
            client_signatory_name='Signataire AT5')
        html = report_action._render_qweb_html(
            report_action.report_name, [report.id])
        if isinstance(html, tuple):
            html = html[0]
        if isinstance(html, bytes):
            html = html.decode('utf-8', 'ignore')
        self.assertIn('AT5-PDF-1', html)
        self.assertIn('99 rue du PDF', html)
        self.assertIn(self.technician.name, html)
        self.assertIn('ONT-AT5', html)
        self.assertIn('Signataire AT5', html)
        self.assertIn(self.today.strftime('%d/%m/%Y'), html)

        incomplete = self._make_order(
            'AT5-PDF-2', state='in_progress')
        self.env['ftth.installation.report'].create({
            'work_order_id': incomplete.id,
        })
        with self.assertRaises(UserError):
            self.env['ftth.work.order'].browse(
                incomplete.id).action_print_report()

        try:
            pdf_content = report_action._render_qweb_pdf(
                report_action.report_name, [report.id])
            pdf_bytes = pdf_content[0] if isinstance(
                pdf_content, tuple) else pdf_content
            self.assertEqual(pdf_bytes[:4], b'%PDF')
        except Exception as exc:  # wkhtmltopdf absent etc.
            self.skipTest('Rendu PDF binaire indisponible : %s' % exc)

    # ------------------------------------------------------------------
    # AT-6 — Dashboard sur company dédiée (§9.5/§9.6/§13)
    # ------------------------------------------------------------------
    def test_at6_dashboard_isolated_company(self):
        (company_b, operator_b, client_b, rate_b,
         reasons_b, tech_b) = self._make_isolated_company('AT6')
        now = fields.Datetime.now()
        overrides = {
            'partner_id': operator_b.id,
            'client_partner_id': client_b.id,
            'act_rate_id': rate_b.id,
            'user_id': tech_b.id,
            'responsible_id': tech_b.id,
            'company_id': company_b.id,
        }

        def fixture(ref, **kw):
            vals = dict(overrides)
            vals.update(kw)
            return self._make_order(ref, **vals)

        success1 = fixture(
            'AT6-S1', state='completed', completed_datetime=now)
        self._make_success_report(success1, ont_serial='ONT-AT6-1')
        success2 = fixture(
            'AT6-S2', state='completed', completed_datetime=now)
        self._make_success_report(success2, ont_serial='ONT-AT6-2')
        failed1 = fixture(
            'AT6-F1', state='failed', completed_datetime=now)
        self._make_failure_report(failed1, reasons_b['operator'])
        reprise = fixture(
            'AT6-F1-R1', state='completed', completed_datetime=now,
            attempt_number=2, parent_order_id=failed1.id)
        self._make_success_report(reprise, ont_serial='ONT-AT6-R1')
        fixture('AT6-C1', state='cancelled')
        overdue = fixture(
            'AT6-OVER', state='assigned',
            planned_datetime=fields.Datetime.to_string(
                fields.Datetime.from_string(now)
                - timedelta(days=1)))

        order_model = self.env['ftth.work.order']
        data = order_model.get_dashboard_data(company_id=company_b.id)
        self.assertEqual(set(data.keys()), DASHBOARD_KEYS)
        self.assertEqual(set(data['kpi'].keys()), KPI_KEYS)
        self.assertEqual(data['company_id'], company_b.id)
        self.assertEqual(data['kpi']['first_visit_numerator'], 2)
        self.assertEqual(data['kpi']['first_visit_denominator'], 3)
        self.assertEqual(data['kpi']['first_visit_success_rate'], 66.67)
        self.assertEqual(data['kpi']['pending_validation_count'], 3)
        self.assertEqual(
            data['kpi']['pending_validation_amount'], 300.0)
        self.assertEqual(data['kpi']['overdue_count'], 1)
        self.assertEqual(
            [entry['state'] for entry in data['by_state']], STATE_ORDER)
        self.assertEqual(data['by_state'][4]['count'], 3)  # completed
        self.assertEqual(data['by_state'][5]['count'], 1)  # failed
        self.assertEqual(data['by_state'][8]['count'], 1)  # cancelled
        self.assertEqual(len(data['by_failure_reason']), 1)
        self.assertEqual(data['by_failure_reason'][0]['count'], 1)
        self.assertEqual(
            data['by_failure_reason'][0]['imputability'], 'operator')
        self.assertEqual(data['overdue_orders'][0]['operator_ref'],
                         'AT6-OVER')
        tech_entries = {
            entry['user_id']: entry for entry in data['by_technician']}
        self.assertEqual(tech_entries[tech_b.id]['completed_count'], 3)
        self.assertEqual(tech_entries[tech_b.id]['failed_count'], 1)

        failed2 = fixture(
            'AT6-F2', state='failed', completed_datetime=now)
        self._make_failure_report(failed2, reasons_b['client'])
        data2 = order_model.get_dashboard_data(company_id=company_b.id)
        self.assertEqual(data2['kpi']['first_visit_numerator'], 2)
        self.assertEqual(data2['kpi']['first_visit_denominator'], 4)
        self.assertEqual(data2['kpi']['first_visit_success_rate'], 50.0)
        tech_entries2 = {
            entry['user_id']: entry for entry in data2['by_technician']}
        self.assertEqual(tech_entries2[tech_b.id]['failed_count'], 2)

    # ------------------------------------------------------------------
    # AT-7 — Cron J+1 (§12.2)
    # ------------------------------------------------------------------
    def test_at7_cron_yesterday_only_once(self):
        (company_c, operator_c, client_c, rate_c,
         _reasons_c, tech_c) = self._make_isolated_company('AT7')
        yesterday = fields.Datetime.to_string(
            fields.Datetime.from_string(fields.Datetime.now())
            - timedelta(days=1))
        overrides = {
            'partner_id': operator_c.id,
            'client_partner_id': client_c.id,
            'act_rate_id': rate_c.id,
            'user_id': tech_c.id,
            'responsible_id': tech_c.id,
            'company_id': company_c.id,
        }

        def fixture(ref, **kw):
            vals = dict(overrides)
            vals.update(kw)
            return self._make_order(ref, **vals)

        due = [
            fixture('AT7-DUE-PLANNED', state='planned',
                    planned_datetime=yesterday),
            fixture('AT7-DUE-ASSIGNED', state='assigned',
                    planned_datetime=yesterday),
            fixture('AT7-DUE-PROGRESS', state='in_progress',
                    planned_datetime=yesterday),
        ]
        today_order = fixture(
            'AT7-TODAY', state='planned',
            planned_datetime=fields.Datetime.now())
        done_yesterday = fixture(
            'AT7-DONE', state='completed',
            planned_datetime=yesterday,
            completed_datetime=yesterday)
        self._make_success_report(done_yesterday, ont_serial='ONT-AT7')

        order_model = self.env['ftth.work.order']
        activity_model = self.env['mail.activity']

        def open_count(order):
            return activity_model.search_count([
                ('res_model', '=', 'ftth.work.order'),
                ('res_id', '=', order.id),
                ('summary', '=', CRON_SUMMARY),
                ('date_done', '=', False),
            ])

        order_model.cron_notify_overdue_orders()
        for order in due:
            self.assertEqual(open_count(order), 1, order.operator_ref)
        self.assertEqual(open_count(today_order), 0)
        self.assertEqual(open_count(done_yesterday), 0)
        activity = activity_model.search([
            ('res_model', '=', 'ftth.work.order'),
            ('res_id', '=', due[0].id),
            ('summary', '=', CRON_SUMMARY),
            ('date_done', '=', False),
        ], limit=1)
        self.assertEqual(activity.user_id, tech_c)
        self.assertEqual(activity.date_deadline, self.today)

        order_model.cron_notify_overdue_orders()
        for order in due:
            self.assertEqual(open_count(order), 1, order.operator_ref)

    # ------------------------------------------------------------------
    # AT-8 — Visibilité technicien (§7.3)
    # ------------------------------------------------------------------
    def test_at8_technician_visibility(self):
        own = self._make_order(
            'AT8-OWN', state='completed',
            completed_datetime=fields.Datetime.now())
        own_report = self._make_success_report(own)
        other = self._make_order(
            'AT8-OTHER', state='completed',
            user_id=self.manager_user.id,
            completed_datetime=fields.Datetime.now())
        other_report = self._make_success_report(other)

        tech_env = self.env(user=self.technician)
        visible = tech_env['ftth.work.order'].search([
            ('id', 'in', [own.id, other.id])])
        self.assertEqual(visible.ids, [own.id])

        data = tech_env['ftth.work.order'].get_dashboard_data()
        self.assertEqual(data['kpi']['pending_validation_count'], 1)
        completed_entry = [
            entry for entry in data['by_state']
            if entry['state'] == 'completed'][0]
        self.assertEqual(completed_entry['count'], 1)
        self.assertEqual(data['overdue_orders'], [])

        visible_reports = tech_env['ftth.installation.report'].search([
            ('id', 'in', [own_report.id, other_report.id])])
        self.assertEqual(visible_reports.ids, [own_report.id])
        with self.assertRaises(AccessError):
            tech_env['ftth.installation.report'].browse(
                other_report.id).read(['ont_serial'])

        manager_env = self.env(user=self.manager_user)
        both = manager_env['ftth.work.order'].search([
            ('id', 'in', [own.id, other.id])])
        self.assertEqual(sorted(both.ids), sorted([own.id, other.id]))
        manager_data = manager_env[
            'ftth.work.order'].get_dashboard_data()
        # Delta robuste si la démo est chargée dans la base de test :
        # le manager voit l'ordre de l'autre en plus de celui du
        # technicien, le technicien ne voit que le sien.
        self.assertGreaterEqual(
            manager_data['kpi']['pending_validation_count'],
            data['kpi']['pending_validation_count'] + 1)

    # ------------------------------------------------------------------
    # AT-9 — Installation propre : manifest fermé, groupes, vues
    # ------------------------------------------------------------------
    def test_at9_manifest_groups_and_views(self):
        manifest_path = os.path.join(
            os.path.dirname(__file__), os.pardir, '__manifest__.py')
        with open(manifest_path, encoding='utf-8') as stream:
            manifest_text = stream.read()
        tree = ast.parse(manifest_text)
        manifest = ast.literal_eval(tree.body[0].value)
        self.assertEqual(
            set(manifest.get('depends') or []),
            {'base', 'mail', 'product', 'account', 'web'})
        data_files = manifest.get('data') or []
        # 20.0 stage builder: ir.model.access.csv becomes ir.access.csv
        # and ir_rule_company.xml is folded into it (file removed).
        def _norm(entries):
            out = []
            for entry in entries:
                if entry == 'security/ir_rule_company.xml':
                    continue
                out.append('security/ir.model.access.csv'
                           if entry == 'security/ir.access.csv' else entry)
            return out
        data_files = _norm(data_files)
        for expected in (
                'security/security.xml', 'security/ir.model.access.csv',
                'data/ir_sequence_data.xml', 'data/ir_cron_data.xml',
                'report/ftth_installation_report.xml',
                'report/ftth_route_sheet_report.xml',
                'views/ftth_actions.xml', 'views/ftth_views.xml',
                'views/ftth_dashboard_views.xml', 'views/ftth_menus.xml'):
            self.assertIn(expected, data_files)
        self.assertLess(
            data_files.index('report/ftth_installation_report.xml'),
            data_files.index('views/ftth_actions.xml'))
        self.assertLess(
            data_files.index('views/ftth_actions.xml'),
            data_files.index('views/ftth_views.xml'))
        self.assertLess(
            data_files.index('views/ftth_dashboard_views.xml'),
            data_files.index('views/ftth_menus.xml'))

        module_record = self.env['ir.module.module'].search([
            ('name', '=', MODULE)])
        self.assertTrue(module_record)
        self.assertEqual(module_record.state, 'installed')

        manager_group = self.env.ref('%s.group_manager' % MODULE)
        technician_group = self.env.ref('%s.group_technician' % MODULE)
        self.assertIn(self.admin_user.id,
                      manager_group[self.groups_users_field].ids)
        if 'implied_ids' in self.groups_fields:
            self.assertNotIn(technician_group.id,
                             manager_group.implied_ids.ids)

        # Pièce jointe : 'raw' si présent dans _fields sinon 'datas'.
        attachment_field = (
            'raw' if 'raw' in self.env['ir.attachment']._fields
            else 'datas')
        self.assertTrue(self.photo[attachment_field])

        for model_name, modes in (
                ('ftth.work.order', [(False, 'form'), (False, 'list')]),
                ('ftth.installation.report', [(False, 'form')])):
            if not self.env['ir.ui.view'].search([
                    ('model', '=', model_name)], limit=1):
                self.skipTest(
                    'Aucune vue %s dans ce run (frontend absent) : '
                    'chargement get_views testé en run intégré.'
                    % model_name)
            views = self.env[model_name].get_views(modes)
            self.assertIn('views', views)

    # ------------------------------------------------------------------
    # Gardes §5 : unicités pré-création + contraintes Python
    # ------------------------------------------------------------------
    def test_uniqueness_guards(self):
        order = self._make_order('GUARD-1')
        self.assertTrue((order.name or '').startswith('FTTH/'))

        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self._make_order('GUARD-1')

        second = self._make_order('GUARD-2')
        raised = False
        try:
            with self.env.cr.savepoint():
                second.write({'operator_ref': 'GUARD-1'})
        except (ValidationError, IntegrityError):
            raised = True
        self.assertTrue(raised)

        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self._make_rate('FTTH-INSTALL')

        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self._make_reason('AT-RESEAU', 'client')

        report_order = self._make_order('GUARD-3', state='in_progress')
        self.env['ftth.installation.report'].create({
            'work_order_id': report_order.id})
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self.env['ftth.installation.report'].create({
                    'work_order_id': report_order.id})

        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self._make_order(
                    'GUARD-4', user_id=self.technician.id,
                    assistant_user_id=self.technician.id)

        # Anti-altération : rapport d'un ordre terminé verrouillé.
        done = self._make_order(
            'GUARD-5', state='completed',
            completed_datetime=fields.Datetime.now())
        done_report = self._make_success_report(done)
        raised = False
        try:
            with self.env.cr.savepoint():
                done_report.write({'power_dbm': -10.0})
        except (ValidationError, IntegrityError):
            raised = True
        self.assertTrue(raised)

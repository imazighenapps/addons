# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestBtpSituationPro(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Construction Customer", "is_company": True,
        })
        cls.contract = cls.env["btp.contract"].create({
            "name": "Demo site contract",
            "partner_id": cls.partner.id,
            "retention_rate": 5.0,
            "date_start": "2026-01-01",
            "line_ids": [
                (0, 0, {"name": "Earthworks", "quantity": 100.0, "unit": "m3", "unit_price": 50.0}),
                (0, 0, {"name": "Concrete", "quantity": 40.0, "unit": "m3", "unit_price": 200.0}),
            ],
        })

    def _make_situation(self, name, date_to, quantities):
        situation = self.env["btp.situation"].create({
            "name": name,
            "contract_id": self.contract.id,
            "date_from": "2026-01-01",
            "date_to": date_to,
        })
        situation.action_generate_lines()
        for line, qty in zip(situation.line_ids.sorted("contract_line_id"), quantities):
            line.quantity_cumulative = qty
        return situation

    def test_contract_total(self):
        self.assertEqual(self.contract.amount_total, 13000.0)

    def test_first_situation_amounts(self):
        situation = self._make_situation("Situation 1", "2026-01-31", [40.0, 10.0])
        # 40*50 + 10*200 = 4000 gross; 5% retention = 200; net 3800
        self.assertEqual(situation.gross_period, 4000.0)
        self.assertEqual(situation.retention_amount, 200.0)
        self.assertEqual(situation.net_amount, 3800.0)

    def test_second_situation_carries_over(self):
        first = self._make_situation("Situation 1", "2026-01-31", [40.0, 10.0])
        first.action_validate()
        second = self._make_situation("Situation 2", "2026-02-28", [70.0, 25.0])
        # period: (70-40)*50 + (25-10)*200 = 1500 + 3000 = 4500
        self.assertEqual(second.gross_period, 4500.0)
        self.assertEqual(second.gross_cumulative, 8500.0)

    def test_decreasing_cumulative_rejected(self):
        first = self._make_situation("Situation 1", "2026-01-31", [40.0, 10.0])
        first.action_validate()
        second = self.env["btp.situation"].create({
            "name": "Situation 2", "contract_id": self.contract.id,
            "date_from": "2026-02-01", "date_to": "2026-02-28",
        })
        second.action_generate_lines()
        for line in second.line_ids:
            line.quantity_cumulative = 1.0
        with self.assertRaises(Exception):
            second.action_validate()

    def test_situation_report_renders(self):
        situation = self._make_situation("Situation 1", "2026-01-31", [40.0, 10.0])
        situation.action_validate()
        report = self.env.ref("btp_situation_pro.report_btp_situation_action")
        result = self.env["ir.actions.report"]._render_qweb_html(
            report.id, [situation.id])
        html = result[0] if isinstance(result, tuple) else result
        if isinstance(html, bytes):
            html = html.decode("utf-8", errors="ignore")
        self.assertIn("Demo site contract", html)
        self.assertIn("3800", html.replace("\xa0", " "))

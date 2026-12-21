# -*- coding: utf-8 -*-
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

USER_GROUP = 'mobility_equipment_rental_manager.mobility_rental_group_user'
MANAGER_GROUP = \
    'mobility_equipment_rental_manager.mobility_rental_group_manager'


@tagged('post_install', '-at_install')
class TestMobilityAccess(TransactionCase):

    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.group_user = self.env.ref(USER_GROUP)
        self.group_manager = self.env.ref(MANAGER_GROUP)
        self.partner = self.env['res.partner'].create(
            {'name': 'Mob Access Partner'})
        self.equipment = self.env['mob.equipment'].create({
            'name': 'Access Equipment',
            'serial_number': 'ACCESS-EQ-001',
            'category': 'wheelchair',
        })

    def _make_user(self, login, groups, company=None):
        company = company or self.company
        # Odoo 19/20 renamed res.users.groups_id to group_ids.
        group_field = 'groups_id' if 'groups_id' in \
            self.env['res.users']._fields else 'group_ids'
        return self.env['res.users'].create({
            'name': login,
            'login': login,
            'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            group_field: [(6, 0, [g.id for g in groups])],
        })

    def test_at23_groups_and_acl(self):
        mob_user = self._make_user(
            'mob.user@example.com', [self.group_user])
        plain_user = self._make_user('mob.plain@example.com', [])
        self.assertTrue(mob_user.has_group(USER_GROUP))
        self.assertFalse(plain_user.has_group(USER_GROUP))
        # Without the group: no model access at all (menus are bound to
        # the same groups by the frontend views).
        with self.assertRaises(AccessError):
            self.env(user=plain_user)['mob.equipment'].search(
                [('serial_number', '=', 'ACCESS-EQ-001')])
        menu = self.env.ref(
            'mobility_equipment_rental_manager.menu_mob_root',
            raise_if_not_found=False)
        if menu:
            menu_groups = menu.groups_id if 'groups_id' in \
                menu._fields else menu.group_ids
            self.assertIn(self.group_user, menu_groups)
        # Mob user cannot unlink an equipment (perm_unlink=0).
        with self.assertRaises(AccessError):
            self.env(user=mob_user)['mob.equipment'].browse(
                self.equipment.id).unlink()
        # Mob user cannot write a billing period (perm_write=0).
        period = self.env['mob.billing.period'].create({
            'partner_id': self.partner.id,
            'period': date.today().strftime('%Y-%m'),
        })
        with self.assertRaises(AccessError):
            self.env(user=mob_user)['mob.billing.period'].browse(
                period.id).write({'period': '2099-01'})
        # Manager can unlink.
        own = self.env['mob.equipment'].create({
            'name': 'Manager Own',
            'serial_number': 'ACCESS-EQ-002',
            'category': 'walker',
        })
        own.unlink()
        self.assertFalse(own.exists())
        # Retire is manager-only even for a user with write access.
        with self.assertRaises(ValidationError):
            self.env(user=mob_user)['mob.equipment'].browse(
                self.equipment.id).action_retire()
        # Reopening a contract is manager-only.
        contract = self.env['mob.contract'].create({
            'partner_id': self.partner.id,
            'start_date': date.today() - timedelta(days=10),
            'end_date': date.today() - timedelta(days=1),
        })
        contract.write({'state': 'ended'})
        with self.assertRaises(ValidationError):
            self.env(user=mob_user)['mob.contract'].browse(
                contract.id).action_back_to_draft()
        # Manager reopening works.
        contract.action_back_to_draft()
        self.assertEqual(contract.state, 'draft')

    def test_at22_multi_company_isolation(self):
        company_b = self.env['res.company'].create(
            {'name': 'Mob Access Company B'})
        self.env.user.write({'company_ids': [(4, company_b.id)]})
        user_b = self._make_user(
            'mob.b@example.com', [self.group_user], company=company_b)
        contract = self.env['mob.contract'].create({
            'partner_id': self.partner.id,
            'line_ids': [fields.Command.create({
                'equipment_id': self.equipment.id,
                'monthly_price': 10.0,
            })],
        })
        period = self.env['mob.billing.period'].create({
            'partner_id': self.partner.id,
            'period': date.today().strftime('%Y-%m'),
        })
        env_b = self.env(user=user_b)
        self.assertFalse(env_b['mob.equipment'].search([
            ('serial_number', '=', 'ACCESS-EQ-001')]))
        self.assertFalse(env_b['mob.contract'].search([
            ('id', '=', contract.id)]))
        self.assertFalse(env_b['mob.contract.line'].search([
            ('contract_id', '=', contract.id)]))
        self.assertFalse(env_b['mob.billing.period'].search([
            ('id', '=', period.id)]))
        self.assertFalse(env_b['mob.billing.line'].search([]))
        # Sanity: company A records are visible to the admin user.
        self.assertTrue(self.env['mob.equipment'].search([
            ('serial_number', '=', 'ACCESS-EQ-001')]))

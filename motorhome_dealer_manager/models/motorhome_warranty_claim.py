# -*- coding: utf-8 -*-
"""Warranty claim linked to a unit and optionally a repair order.
Amounts are purely informational in V1 (no accounting link)."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

CLAIM_STATE_SELECTION = [
    ('open', 'Open'),
    ('submitted', 'Submitted'),
    ('accepted', 'Accepted'),
    ('refused', 'Refused'),
    ('reimbursed', 'Reimbursed'),
    ('cancelled', 'Cancelled'),
]
FINAL_STATES = ('refused', 'reimbursed', 'cancelled')


class MotorhomeWarrantyClaim(models.Model):
    _name = 'motorhome.warranty.claim'
    _description = 'Motorhome Warranty Claim'
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(string='Reference', required=True, default='New',
                       copy=False, index=True)
    unit_id = fields.Many2one(
        comodel_name='motorhome.unit', string='Unit', required=True,
        ondelete='restrict', check_company=True)
    repair_order_id = fields.Many2one(
        comodel_name='motorhome.repair.order', string='Repair Order',
        ondelete='restrict', check_company=True)
    company_id = fields.Many2one(
        comodel_name='res.company', string='Company', required=True,
        default=lambda self: self.env.company, ondelete='restrict',
        index=True)
    currency_id = fields.Many2one(
        comodel_name='res.currency', string='Currency',
        related='company_id.currency_id', store=True, readonly=True)
    manufacturer_ref = fields.Char(string='Manufacturer Reference')
    state = fields.Selection(
        selection=CLAIM_STATE_SELECTION, string='State',
        required=True, default='open')
    date_opened = fields.Date(
        string='Date Opened', required=True,
        default=lambda self: fields.Date.context_today(self))
    date_closed = fields.Date(string='Date Closed')
    amount_claimed = fields.Monetary(
        string='Amount Claimed', required=True, default=0.0,
        currency_field='currency_id')
    amount_reimbursed = fields.Monetary(
        string='Amount Reimbursed', required=True, default=0.0,
        currency_field='currency_id')
    notes = fields.Text(string='Notes')

    # ------------------------------------------------------------------
    # Coherence: same company across unit / order / claim (spec 5.8, 6)
    # ------------------------------------------------------------------
    def _check_coherence(self, unit_id, company_id, repair_order_id=False):
        if unit_id:
            unit = self.env['motorhome.unit'].browse(unit_id)
            if unit and unit.company_id.id != company_id:
                raise ValidationError(_(
                    'The unit belongs to another company than the claim '
                    'company.'))
        if repair_order_id:
            order = self.env['motorhome.repair.order'].browse(
                repair_order_id)
            if order and order.company_id.id != company_id:
                raise ValidationError(_(
                    'The repair order belongs to another company than '
                    'the claim company.'))
            if order and unit_id and order.unit_id.id != unit_id:
                raise ValidationError(_(
                    'The repair order is linked to another unit than '
                    'this claim.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            company_id = vals.get('company_id') or self.env.company.id
            self._check_coherence(
                vals.get('unit_id'), company_id,
                vals.get('repair_order_id'))
            if not vals.get('currency_id'):
                vals['currency_id'] = self.env['res.company'].browse(
                    company_id).currency_id.id or False
            if not vals.get('name') or vals.get('name') == 'New':
                sequence = self.env['ir.sequence'].next_by_code(
                    'motorhome.warranty.claim')
                if sequence:
                    vals['name'] = sequence
        return super().create(vals_list)

    def write(self, vals):
        if {'unit_id', 'company_id', 'repair_order_id'} & set(vals.keys()):
            for record in self:
                self._check_coherence(
                    vals.get('unit_id', record.unit_id.id),
                    vals.get('company_id', record.company_id.id),
                    vals.get('repair_order_id',
                             record.repair_order_id.id))
        return super().write(vals)

    @api.constrains('unit_id', 'company_id', 'repair_order_id')
    def _constrains_coherence(self):
        for claim in self:
            self._check_coherence(
                claim.unit_id.id, claim.company_id.id,
                claim.repair_order_id.id)

    @api.constrains('amount_claimed', 'amount_reimbursed')
    def _constrains_amounts(self):
        for claim in self:
            if claim.amount_claimed < 0:
                raise ValidationError(_(
                    'The claimed amount cannot be negative.'))
            if claim.amount_reimbursed < 0:
                raise ValidationError(_(
                    'The reimbursed amount cannot be negative.'))

    # ------------------------------------------------------------------
    # Transitions (spec 9.4)
    # ------------------------------------------------------------------
    def _transition(self, from_states, to_state):
        for claim in self:
            if claim.state not in from_states:
                raise ValidationError(_(
                    'This transition is not allowed from state %s.',
                    claim.state))
            vals = {'state': to_state}
            if to_state in FINAL_STATES:
                vals['date_closed'] = fields.Date.context_today(claim)
            claim.write(vals)
        return True

    def action_submit(self):
        return self._transition(('open',), 'submitted')

    def action_accept(self):
        return self._transition(('submitted',), 'accepted')

    def action_refuse(self):
        return self._transition(('open', 'submitted'), 'refused')

    def action_reimburse(self):
        for claim in self:
            if claim.state != 'accepted':
                raise ValidationError(_(
                    'Only an accepted claim can be reimbursed.'))
            if claim.amount_reimbursed <= 0:
                raise ValidationError(_(
                    'Enter a reimbursed amount greater than 0 before '
                    'reimbursing.'))
        return self._transition(('accepted',), 'reimbursed')

    def action_cancel(self):
        return self._transition(
            ('open', 'submitted', 'accepted'), 'cancelled')

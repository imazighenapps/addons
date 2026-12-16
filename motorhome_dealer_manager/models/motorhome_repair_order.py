# -*- coding: utf-8 -*-
"""Workshop repair order with workflow gates (spec 5.5, 9.1, 9.1.1)."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

ORDER_TYPE_SELECTION = [
    ('annual_service', 'Annual Service'),
    ('repair', 'Repair'),
    ('accessory_install', 'Accessory Installation'),
    ('winterization', 'Winterization'),
    ('recommissioning', 'Recommissioning'),
    ('diagnostic', 'Diagnostic'),
]

ORDER_STATE_SELECTION = [
    ('draft', 'Draft'),
    ('quote_accepted', 'Quote Accepted'),
    ('in_workshop', 'In Workshop'),
    ('checklist', 'Checklist'),
    ('done', 'Done'),
    ('invoiced', 'Invoiced (draft created)'),
    ('cancelled', 'Cancelled'),
]

class MotorhomeRepairOrder(models.Model):
    _name = 'motorhome.repair.order'
    _description = 'Motorhome Repair Order'
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(string='Reference', required=True, default='New',
                       copy=False, index=True)
    unit_id = fields.Many2one(
        comodel_name='motorhome.unit', string='Unit', required=True,
        ondelete='restrict', check_company=True)
    partner_id = fields.Many2one(
        comodel_name='res.partner', string='Owner',
        related='unit_id.owner_id', store=True, readonly=True)
    company_id = fields.Many2one(
        comodel_name='res.company', string='Company', required=True,
        default=lambda self: self.env.company, ondelete='restrict',
        index=True)
    currency_id = fields.Many2one(
        comodel_name='res.currency', string='Currency',
        related='company_id.currency_id', store=True, readonly=True)
    order_type = fields.Selection(
        selection=ORDER_TYPE_SELECTION, string='Order Type',
        required=True, default='annual_service')
    service_date = fields.Date(
        string='Service Date', required=True,
        default=lambda self: fields.Date.context_today(self))
    state = fields.Selection(
        selection=ORDER_STATE_SELECTION, string='State',
        required=True, default='draft')
    technician_id = fields.Many2one(
        comodel_name='res.users', string='Technician')
    zone_ids = fields.One2many(
        comodel_name='motorhome.repair.zone', inverse_name='order_id',
        string='Zones')
    line_ids = fields.One2many(
        comodel_name='motorhome.repair.line', inverse_name='order_id',
        string='Parts & Labor Lines')
    amount_parts = fields.Monetary(
        string='Parts Total', required=True, default=0.0,
        compute='_compute_amounts', store=True,
        currency_field='currency_id')
    amount_labor = fields.Monetary(
        string='Labor Total', required=True, default=0.0,
        compute='_compute_amounts', store=True,
        currency_field='currency_id')
    amount_total = fields.Monetary(
        string='Total (excl. tax)', required=True, default=0.0,
        compute='_compute_amounts', store=True,
        currency_field='currency_id')
    warranty_claim_ids = fields.One2many(
        comodel_name='motorhome.warranty.claim',
        inverse_name='repair_order_id', string='Warranty Claims')
    storage_contract_id = fields.Many2one(
        comodel_name='motorhome.storage.contract',
        string='Storage Contract', ondelete='restrict',
        check_company=True)
    quote_accepted_by = fields.Char(string='Quote Accepted By')
    quote_accepted_date = fields.Datetime(string='Quote Accepted Date')
    date_done = fields.Datetime(string='Date Done')
    invoice_id = fields.Many2one(
        comodel_name='account.move', string='Invoice (draft)',
        ondelete='set null', readonly=True)
    cancellation_reason = fields.Char(string='Cancellation Reason')
    opened_zone_count = fields.Integer(
        string='Opened Zones', compute='_compute_zone_counts')
    completed_zone_count = fields.Integer(
        string='Completed Zones', compute='_compute_zone_counts')
    notes = fields.Text(string='Notes')

    # ------------------------------------------------------------------
    # Totals (stored computes, spec 7.3)
    # ------------------------------------------------------------------
    @api.depends('line_ids.line_type', 'line_ids.subtotal')
    def _compute_amounts(self):
        for order in self:
            amount_parts = 0.0
            amount_labor = 0.0
            for line in order.line_ids:
                if line.line_type == 'part':
                    amount_parts += line.subtotal
                elif line.line_type == 'labor':
                    amount_labor += line.subtotal
            order.amount_parts = amount_parts
            order.amount_labor = amount_labor
            order.amount_total = amount_parts + amount_labor

    @api.depends('zone_ids.is_open', 'zone_ids.checklist_completed')
    def _compute_zone_counts(self):
        for order in self:
            opened = [zone for zone in order.zone_ids if zone.is_open]
            order.opened_zone_count = len(opened)
            order.completed_zone_count = len([
                zone for zone in opened if zone.checklist_completed])

    # ------------------------------------------------------------------
    # Company coherence guards: pre-create / pre-write + constrains.
    # ------------------------------------------------------------------
    def _check_company_coherence(self, unit_id, company_id,
                                 storage_contract_id=False):
        if unit_id:
            unit = self.env['motorhome.unit'].browse(unit_id)
            if unit and unit.company_id.id != company_id:
                raise ValidationError(_(
                    'The unit belongs to another company than the '
                    'repair order company.'))
        if storage_contract_id and unit_id:
            contract = self.env['motorhome.storage.contract'].browse(
                storage_contract_id)
            if contract and contract.unit_id.id != unit_id:
                raise ValidationError(_(
                    'The storage contract is linked to another unit '
                    'than this repair order.'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            company_id = vals.get('company_id') or self.env.company.id
            self._check_company_coherence(
                vals.get('unit_id'), company_id,
                vals.get('storage_contract_id'))
            # Stored related partner: inherit explicitly at create so
            # demo/same-transaction creates never insert a NULL owner.
            if vals.get('unit_id') and not vals.get('partner_id'):
                vals['partner_id'] = self.env['motorhome.unit'].browse(
                    vals['unit_id']).owner_id.id or False
            if not vals.get('currency_id'):
                vals['currency_id'] = self.env['res.company'].browse(
                    company_id).currency_id.id or False
            if not vals.get('name') or vals.get('name') == 'New':
                sequence = self.env['ir.sequence'].next_by_code(
                    'motorhome.repair.order')
                if sequence:
                    vals['name'] = sequence
        return super().create(vals_list)

    def write(self, vals):
        if {'unit_id', 'company_id', 'storage_contract_id'} & set(
                vals.keys()):
            for record in self:
                self._check_company_coherence(
                    vals.get('unit_id', record.unit_id.id),
                    vals.get('company_id', record.company_id.id),
                    vals.get('storage_contract_id',
                             record.storage_contract_id.id))
        return super().write(vals)

    @api.constrains('unit_id', 'company_id', 'storage_contract_id')
    def _constrains_company_coherence(self):
        for order in self:
            self._check_company_coherence(
                order.unit_id.id, order.company_id.id,
                order.storage_contract_id.id)

    # ------------------------------------------------------------------
    # Workflow buttons (spec 9.1)
    # ------------------------------------------------------------------
    def action_accept_quote(self):
        for order in self:
            if order.state != 'draft':
                raise ValidationError(_(
                    'The quote can only be accepted from Draft state.'))
            if not order.quote_accepted_by:
                raise ValidationError(_(
                    'Enter the name of the customer who accepted the quote'))
            order.write({
                'state': 'quote_accepted',
                'quote_accepted_date': fields.Datetime.now(),
            })
        return True

    def action_start_workshop(self):
        for order in self:
            if order.state != 'quote_accepted':
                raise ValidationError(_(
                    'Workshop work requires a traced accepted quote '
                    '(state Quote Accepted).'))
            if not order.quote_accepted_date or \
                    not order.quote_accepted_by:
                raise ValidationError(_(
                    'The accepted quote (name and date) must be '
                    'recorded before starting workshop work.'))
            order.state = 'in_workshop'
        return True

    def action_start_checklist(self):
        for order in self:
            if order.state != 'in_workshop':
                raise ValidationError(_(
                    'Checklist phase requires state In Workshop.'))
            if not any(zone.is_open for zone in order.zone_ids):
                raise ValidationError(_(
                    'Open at least one zone before starting the '
                    'checklist phase.'))
            order.state = 'checklist'
        return True

    def action_mark_done(self):
        for order in self:
            if order.state != 'checklist':
                raise ValidationError(_(
                    'An order can only be completed from the Checklist '
                    'phase.'))
            opened_zones = [zone for zone in order.zone_ids
                            if zone.is_open]
            if not opened_zones:
                raise ValidationError(_(
                    'Open at least one zone before completing.'))
            incomplete = [zone for zone in opened_zones
                          if not zone.checklist_completed]
            if incomplete:
                zone_labels = {
                    'engine': _('Engine'),
                    'habitation': _('Habitation'),
                    'accessories': _('Accessories'),
                }
                names = ', '.join(
                    zone_labels.get(zone.zone_type, zone.zone_type)
                    for zone in incomplete)
                raise ValidationError(_(
                    'Checklist incomplete for zone(s): %s. Fill every '
                    'required item of each open zone.', names))
            order.write({
                'state': 'done',
                'date_done': fields.Datetime.now(),
            })
            if order.order_type == 'annual_service' and order.service_date:
                self._apply_annual_service_dates(order)
        return True

    def _apply_annual_service_dates(self, order):
        """Deadlines after an annual service (spec 7.7): only open
        zones move a deadline, accessories never do."""
        unit = order.unit_id
        engine_done = False
        habitation_done = False
        for zone in order.zone_ids:
            if not zone.is_open:
                continue
            if zone.zone_type == 'engine':
                engine_done = True
            elif zone.zone_type == 'habitation':
                habitation_done = True
        vals = {}
        if engine_done:
            vals['last_engine_service_date'] = order.service_date
        if habitation_done:
            vals['last_habitation_service_date'] = order.service_date
        if vals:
            unit.write(vals)

    def action_create_invoice_draft(self):
        """Create (once) the draft customer invoice. Never posted."""
        self.ensure_one()
        if self.invoice_id and self.invoice_id.state != 'cancel':
            return self.invoice_id
        if self.state not in ('done', 'invoiced'):
            raise ValidationError(_(
                'A draft invoice can only be created from a completed '
                'order (Done / Invoiced).'))
        move_model = self.env['account.move']
        journal = move_model._motorhome_get_sale_journal(self.company_id)
        invoice_lines = []
        ordered_lines = self.line_ids.sorted(
            key=lambda line: (line.sequence, line.id))
        for line in ordered_lines:
            try:
                account = move_model._motorhome_resolve_income_account(
                    line.product_id, self.company_id)
            except ValidationError:
                raise ValidationError(_(
                    'Configurez un compte de revenu sur le produit ou '
                    'in the company (line: %s)', line.description))
            line_vals = {
                'product_id': line.product_id.id or False,
                'name': line.description,
                'quantity': line.quantity,
                'price_unit': line.price_unit,
                'account_id': account.id,
                'tax_ids': [fields.Command.set([])],
            }
            invoice_lines.append(fields.Command.create(line_vals))
        move = move_model.create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'journal_id': journal.id,
            'invoice_date': self.service_date,
            'ref': self.name,
            'invoice_line_ids': invoice_lines,
        })
        self.write({'invoice_id': move.id, 'state': 'invoiced'})
        return move

    def action_cancel(self):
        for order in self:
            if order.state in ('done', 'invoiced', 'cancelled'):
                raise ValidationError(_(
                    'A completed or invoiced order cannot be cancelled '
                    'here; correct it through the invoice instead.'))
            if not order.cancellation_reason:
                raise ValidationError(_(
                    'Enter a cancellation reason before cancelling.'))
            order.state = 'cancelled'
        return True

    # ------------------------------------------------------------------
    # Prints (spec section 11). config=False avoids the layout wizard.
    # ------------------------------------------------------------------
    def action_print_repair_order(self):
        self.ensure_one()
        action = self.env.ref(
            'motorhome_dealer_manager.report_motorhome_repair_order')
        return action.report_action(self, config=False)

    def action_print_annual_attestation(self):
        self.ensure_one()
        action = self.env.ref(
            'motorhome_dealer_manager.report_motorhome_annual_attestation')
        return action.report_action(self, config=False)

    def action_print_storage_voucher(self):
        """Print the storage voucher of the linked contract, if any."""
        self.ensure_one()
        contract = self.storage_contract_id
        if not contract:
            raise ValidationError(_(
                'No storage contract is linked to this order.'))
        month = fields.Date.context_today(self).strftime('%Y-%m')
        data = {'billing_month': month}
        if self.order_type in ('winterization', 'recommissioning'):
            data['voucher_type'] = self.order_type
        action = self.env.ref(
            'motorhome_dealer_manager.report_motorhome_storage_voucher')
        return action.report_action(contract, data=data, config=False)

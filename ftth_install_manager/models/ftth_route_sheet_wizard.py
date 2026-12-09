# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class FtthRouteSheetWizard(models.TransientModel):
    _name = 'ftth.route_sheet.wizard'
    _description = 'Feuille de route FTTH journalière'

    user_id = fields.Many2one(
        'res.users', string='Technicien', required=True,
        domain="[('share', '=', False)]",
        help='Technicien de la feuille de route.')
    sheet_date = fields.Date(
        string='Date de la feuille', required=True,
        default=lambda self: fields.Date.context_today(self))
    company_id = fields.Many2one(
        'res.company', string='Société', required=True,
        default=lambda self: self.env.company)

    def get_route_orders(self):
        """Ordres du technicien à la date (§4.6), tri figé."""
        self.ensure_one()
        return self.env['ftth.work.order'].search([
            ('user_id', '=', self.user_id.id),
            ('scheduled_date', '=', self.sheet_date),
            ('company_id', '=', self.company_id.id),
            ('state', 'in', ('planned', 'assigned', 'in_progress')),
        ], order='planned_datetime, id')

    def action_print_route(self):
        self.ensure_one()
        if not self.get_route_orders():
            raise UserError(_(
                'Aucun ordre FTTH pour ce technicien à cette date'))
        report_action = self.env.ref(
            'ftth_install_manager.ftth_route_sheet_pdf',
            raise_if_not_found=False)
        if not report_action:
            raise UserError(_(
                'Le rapport PDF « Feuille de route FTTH » est '
                'introuvable : le module n\'est pas entièrement '
                'installé.'))
        # config=False obligatoire (§14.2) : sinon le redirect vers
        # le configurateur de layout prend la main.
        return report_action.report_action(self, config=False)

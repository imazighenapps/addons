# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _domain_or(domains):
    """OR of conjunctions of plain leaves, in direct Polish notation.

    Built by hand instead of odoo.osv.expression so the module keeps
    working unchanged on 19/20 where that helper moves around.  Each
    conjunction is a complete prefix expression, so concatenating
    '|' + conj + rest is a valid OR chain.
    """
    domains = [domain for domain in domains if domain]
    if not domains:
        return [('id', 'in', [])]

    def _conjunct(domain):
        if len(domain) == 1:
            return list(domain)
        return ['&'] + list(domain)

    result = _conjunct(domains[-1])
    for domain in reversed(domains[:-1]):
        result = ['|'] + _conjunct(domain) + result
    return result


class ExhibitionShow(models.Model):
    _name = 'exhibition.show'
    _description = 'Salon'
    _order = 'start_date, id'
    _rec_name = 'name'

    organizer_id = fields.Many2one(
        'res.partner', string='Organisateur', required=True, index=True,
        ondelete='restrict', check_company=False)
    company_id = fields.Many2one(
        'res.company', string='Société', required=True, index=True,
        default=lambda self: self.env.company, ondelete='restrict')
    name = fields.Char(string='Nom du salon', required=True)
    venue_name = fields.Char(string='Lieu / hall', required=True)
    city = fields.Char(string='Ville', required=True)
    country_id = fields.Many2one(
        'res.country', string='Pays', ondelete='restrict')
    allocated_stand_number = fields.Char(
        string='N° de stand alloué',
        help='Numéro attribué par l\'organisateur (texte libre).')
    start_date = fields.Date(string='Début du salon', required=True)
    end_date = fields.Date(string='Fin du salon', required=True)
    mounting_start = fields.Datetime(
        string='Début de montage imposé', required=True)
    mounting_end = fields.Datetime(
        string='Fin de montage imposée', required=True)
    dismantling_start = fields.Datetime(
        string='Début de démontage imposé', required=True)
    dismantling_end = fields.Datetime(
        string='Fin de démontage imposée', required=True)
    notes = fields.Text(string='Notes')
    deployment_ids = fields.One2many(
        'exhibition.deployment', 'show_id', string='Déploiements')
    mounting_window_status = fields.Selection(
        [('upcoming', 'À venir'),
         ('open_now', 'Fenêtre ouverte'),
         ('passed', 'Fenêtre dépassée')],
        string='Fenêtre de montage',
        compute='_compute_mounting_window_status',
        search='_search_mounting_window_status')
    active = fields.Boolean(string='Actif', default=True)

    def unlink(self):
        for show in self:
            if show.deployment_ids:
                raise ValidationError(_(
                    'Le salon « %(name)s » a des déploiements : il ne '
                    'peut pas être supprimé.', name=show.name))
        return super().unlink()

    @api.constrains('start_date', 'end_date', 'mounting_start',
                    'mounting_end', 'dismantling_start',
                    'dismantling_end')
    def _check_show_dates(self):
        for show in self:
            if show.start_date and show.end_date \
                    and show.end_date < show.start_date:
                raise ValidationError(_(
                    'La date de fin du salon « %(name)s » doit être '
                    'postérieure ou égale à la date de début.',
                    name=show.name))
            if show.mounting_start and show.mounting_end \
                    and not show.mounting_start < show.mounting_end:
                raise ValidationError(_(
                    'La fenêtre de montage du salon « %(name)s » est '
                    'incohérente : le début doit précéder la fin.',
                    name=show.name))
            if show.dismantling_start and show.dismantling_end \
                    and not show.dismantling_start < show.dismantling_end:
                raise ValidationError(_(
                    'La fenêtre de démontage du salon « %(name)s » est '
                    'incohérente : le début doit précéder la fin.',
                    name=show.name))
            if show.mounting_end and show.dismantling_start \
                    and show.dismantling_start < show.mounting_end:
                raise ValidationError(_(
                    'Le démontage du salon « %(name)s » ne peut pas '
                    'commencer avant la fin de la fenêtre de montage.',
                    name=show.name))

    @api.depends('mounting_start', 'mounting_end')
    def _compute_mounting_window_status(self):
        now = fields.Datetime.now()
        for show in self:
            if not show.mounting_start:
                show.mounting_window_status = 'upcoming'
            elif show.mounting_start > now:
                show.mounting_window_status = 'upcoming'
            elif show.mounting_end and show.mounting_end < now:
                show.mounting_window_status = 'passed'
            else:
                show.mounting_window_status = 'open_now'

    def _search_mounting_window_status(self, operator, value):
        # Direct domains only: a nested search() inside a search=
        # method returns [] on Odoo 19+ (short-circuit), so the
        # translation must be a plain domain over stored fields.
        if operator not in ('=', 'in'):
            raise UserError(_(
                'Opérateur « %(operator)s » non pris en charge pour la '
                'recherche sur la fenêtre de montage.', operator=operator))
        values = [value] if operator == '=' else list(value or [])
        now = fields.Datetime.now()
        domains = {
            'upcoming': [('mounting_start', '>', now)],
            'open_now': [('mounting_start', '<=', now),
                         ('mounting_end', '>=', now)],
            'passed': [('mounting_end', '<', now)],
        }
        chosen = [domains[item] for item in values if item in domains]
        if not chosen:
            return [('id', 'in', [])]
        return _domain_or(chosen)

# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RestorationReading(models.Model):
    _name = 'restoration.reading'
    _description = 'Relevé d’humidité'
    _order = 'date asc, id asc'
    _check_company_auto = True

    placement_id = fields.Many2one(
        'restoration.placement', string='Placement', required=True, index=True,
        ondelete='cascade', check_company=True)
    # Related stored fields: deliberately NOT required=True (a NOT NULL
    # related field breaks nested inserts from the placement/job form).
    job_id = fields.Many2one(
        'restoration.job', string='Dossier', related='placement_id.job_id',
        store=True, readonly=True, index=True)
    company_id = fields.Many2one(
        'res.company', string='Société', related='placement_id.company_id',
        store=True, readonly=True, index=True)
    date = fields.Datetime(
        string='Date du relevé', required=True, default=fields.Datetime.now,
        index=True)
    humidity = fields.Float(string='Humidité (%)', required=True)
    action_taken = fields.Selection(
        [('none', 'Aucune'),
         ('adjusted', 'Équipement réglé / séchage poursuivi'),
         ('moved', 'Équipement déplacé'),
         ('client_notified', 'Client avisé'),
         ('other', 'Autre')],
        string='Action', required=True, default='none', index=True)
    notes = fields.Text(string='Notes')
    user_id = fields.Many2one(
        'res.users', string='Saisi par', required=True, index=True,
        default=lambda self: self.env.user)

    _sql_constraints = [
        ('restoration_reading_humidity_range',
         'CHECK(humidity >= 0 AND humidity <= 100)',
         'L\'humidité d\'un relevé doit être comprise entre 0 et 100 %.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        # Pre-create guard: the SQL CHECK would otherwise fire at
        # INSERT time, before the @api.constrains validation.
        for vals in vals_list:
            humidity = vals.get('humidity')
            if humidity is not None and not (0 <= humidity <= 100):
                raise ValidationError(_(
                    'L\'humidité d\'un relevé doit être comprise entre '
                    '0 et 100 %% (valeur saisie : %(value)s).',
                    value=humidity))
        return super().create(vals_list)

    def write(self, vals):
        humidity = vals.get('humidity')
        if humidity is not None and not (0 <= humidity <= 100):
            raise ValidationError(_(
                'L\'humidité d\'un relevé doit être comprise entre '
                '0 et 100 %% (valeur saisie : %(value)s).',
                value=humidity))
        return super().write(vals)

    @api.constrains('humidity')
    def _check_humidity_range(self):
        for reading in self:
            if reading.humidity is False or reading.humidity is None:
                continue
            if reading.humidity < 0 or reading.humidity > 100:
                raise ValidationError(_(
                    'L\'humidité d\'un relevé doit être comprise entre '
                    '0 et 100 %% (valeur saisie : %(value)s).',
                    value=reading.humidity))

    @api.constrains('date', 'placement_id')
    def _check_date_within_placement(self):
        for reading in self:
            placement = reading.placement_id
            if not placement or not reading.date:
                continue
            if placement.installed_date and reading.date < placement.installed_date:
                raise ValidationError(_(
                    'Un relevé ne peut pas précéder la pose du matériel '
                    '(%(installed)s).',
                    installed=placement.installed_date))
            if placement.state == 'retrieved' and placement.pickup_date \
                    and reading.date > placement.pickup_date:
                raise ValidationError(_(
                    'Un relevé ne peut pas être postérieur à la reprise '
                    'du matériel (%(pickup)s).',
                    pickup=placement.pickup_date))

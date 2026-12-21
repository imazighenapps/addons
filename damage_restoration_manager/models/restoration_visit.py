# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RestorationVisit(models.Model):
    _name = 'restoration.visit'
    _description = 'Visite de restauration'
    _order = 'date asc, id asc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True

    name = fields.Char(
        string='Référence', default='/', required=True, readonly=True, copy=False)
    job_id = fields.Many2one(
        'restoration.job', string='Dossier', required=True, index=True,
        ondelete='cascade', check_company=True)
    # Related stored company: deliberately NOT required=True (a NOT NULL
    # related field breaks nested inserts from the job form).
    company_id = fields.Many2one(
        'res.company', string='Société', related='job_id.company_id',
        store=True, readonly=True, index=True)
    date = fields.Datetime(
        string='Date', required=True, default=fields.Datetime.now, index=True)
    motif = fields.Selection(
        [('assessment', 'Évaluation'),
         ('drying_check', 'Contrôle de séchage'),
         ('equipment_pickup', 'Reprise de matériel'),
         ('report', 'Rapport'),
         ('other', 'Autre')],
        string='Motif', required=True, default='assessment', index=True)
    technician_ids = fields.Many2many(
        'res.users', 'restoration_visit_tech_rel', 'visit_id', 'user_id',
        string='Techniciens', required=True, check_company=False)
    created_by_id = fields.Many2one(
        'res.users', string='Créée par', required=True, index=True,
        readonly=True, default=lambda self: self.env.user)
    duration_hours = fields.Float(string='Durée indicative (h)', default=1.0)
    contact_on_site = fields.Char(string='Contact sur site')
    notes = fields.Text(string='Notes')

    _sql_constraints = [
        ('restoration_visit_duration_non_negative',
         'CHECK(duration_hours >= 0)',
         'La durée indicative d\'une visite ne peut pas être négative.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'restoration.visit') or '/'
        records = super().create(vals_list)
        # Checked after creation: @api.constrains on a many2many fires
        # during _create validation, before the m2m rows are written,
        # so technician_ids still reads empty there.
        records._check_technician_required()
        return records

    def write(self, vals):
        result = super().write(vals)
        if 'technician_ids' in vals:
            self._check_technician_required()
        return result

    def _check_technician_required(self):
        for visit in self:
            # The m2m cache can still hold the pre-write empty value
            # right after create(); force a fresh read from the DB.
            visit.invalidate_recordset(['technician_ids'])
            if not visit.technician_ids:
                raise ValidationError(_(
                    'Une visite doit indiquer au moins un technicien.'))

    @api.constrains('date', 'job_id')
    def _check_date_after_incident(self):
        for visit in self:
            if visit.date and visit.job_id.incident_date \
                    and visit.date < visit.job_id.incident_date:
                raise ValidationError(_(
                    'Une visite ne peut pas précéder la date de constat '
                    'du dossier (%(incident)s).',
                    incident=visit.job_id.incident_date))

    @api.constrains('duration_hours')
    def _check_duration_non_negative(self):
        for visit in self:
            if (visit.duration_hours or 0) < 0:
                raise ValidationError(_(
                    'La durée indicative d\'une visite ne peut pas être '
                    'négative.'))

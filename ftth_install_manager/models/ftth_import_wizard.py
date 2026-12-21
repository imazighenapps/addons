# -*- coding: utf-8 -*-
import base64
import binascii
import csv
import io
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .ftth_utils import normalize_ref

Command = fields.Command

MAX_IMPORT_LINES = 2000
DATE_FORMATS = ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d')
SEPARATORS = {'comma': ',', 'semicolon': ';'}


class FtthImportWizard(models.TransientModel):
    _name = 'ftth.import.wizard'
    _description = 'Import CSV des ordres FTTH'

    company_id = fields.Many2one(
        'res.company', string='Société', required=True,
        default=lambda self: self.env.company,
        help='Société de tous les ordres créés par cet import.')
    partner_id = fields.Many2one(
        'res.partner', string='Donneur d\'ordre', required=True,
        help='Donneur d\'ordre de tout le fichier (colonne non '
             'mappable en V1).')
    data = fields.Binary(
        string='Fichier CSV', required=True, attachment=False)
    filename = fields.Char(string='Nom du fichier', required=True)
    separator = fields.Selection(
        [('comma', ','), ('semicolon', ';')],
        string='Séparateur', required=True, default='comma')
    map_operator_ref = fields.Char(
        string='Colonne → référence opérateur', required=True,
        help='Nom exact de la colonne source pour operator_ref.')
    map_client_name = fields.Char(
        string='Colonne → nom client final', required=True,
        help='Nom exact du partenaire client final (recherche '
             'puis création si absent).')
    map_client_phone = fields.Char(
        string='Colonne → téléphone client',
        help='Téléphone posé à la création du partenaire seulement.')
    map_installation_address = fields.Char(
        string='Colonne → adresse d\'installation', required=True)
    map_act_type_code = fields.Char(
        string='Colonne → code d\'acte', required=True,
        help='Code lookup de la grille (donneur, code, société).')
    map_planned_datetime = fields.Char(
        string='Colonne → date planifiée', required=True,
        help='Formats acceptés : %Y-%m-%d %H:%M:%S puis %Y-%m-%d.')
    map_user_name = fields.Char(
        string='Colonne → technicien',
        help='Nom exact d\'un utilisateur actif ; vide = non assigné.')
    map_notes = fields.Char(
        string='Colonne → notes',
        help='Notes internes importées sur l\'ordre.')
    preview_headers = fields.Text(
        string='En-têtes détectés', readonly=True)
    preview_line_count = fields.Integer(
        string='Lignes de données', required=True, default=0,
        readonly=True)
    imported_count = fields.Integer(
        string='Ordres créés', required=True, default=0, readonly=True)
    error_count = fields.Integer(
        string='Erreurs', required=True, default=0, readonly=True)
    error_report = fields.Text(string='Rapport d\'erreurs', readonly=True)
    created_order_ids = fields.Many2many(
        'ftth.work.order', string='Ordres créés',
        relation='ftth_import_created_rel',
        column1='wizard_id', column2='order_id', readonly=True)

    # ------------------------------------------------------------------
    # Décodage / parsing (§11.2)
    # ------------------------------------------------------------------
    def _decode_csv_text(self):
        raw = self.data or b''
        # Odoo 20: Binary values are BinaryValue proxies; unwrap to bytes
        if hasattr(raw, 'content'):
            raw = raw.content
        if isinstance(raw, str):
            raw = raw.encode('utf-8')
        # Le champ Binary peut rendre le contenu brut ou son base64
        # selon le chemin de lecture ORM : tenter le décodage
        # base64 strict, replier sur le brut sinon.
        try:
            decoded = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError):
            decoded = raw
        else:
            # Un CSV brut composé uniquement de caractères base64
            # valides resterait ambigu ; on ne garde le décodé que
            # s'il re-donne un texte plausible (présence d'un
            # séparateur ou d'un saut de ligne décodable).
            try:
                decoded_text = decoded.decode('utf-8-sig')
            except UnicodeDecodeError:
                decoded = raw
            else:
                if ('\n' not in decoded_text
                        and SEPARATORS.get(self.separator, ',')
                        not in decoded_text):
                    decoded = raw
        try:
            return decoded.decode('utf-8-sig')
        except UnicodeDecodeError:
            return decoded.decode('utf-8')

    def _parse_csv(self):
        """Retourne (headers, rows) ; rows = lignes de données."""
        text = self._decode_csv_text()
        delimiter = SEPARATORS.get(self.separator or 'comma', ',')
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        rows = list(reader)
        if not rows:
            raise UserError(_(
                'Fichier vide : aucune ligne d\'en-tête détectée.'))
        headers = [(cell or '').strip() for cell in rows[0]]
        if not any(headers):
            raise UserError(_(
                'Fichier sans ligne d\'en-tête : la première ligne '
                'doit nommer les colonnes.'))
        return headers, rows[1:]

    def _required_mappings(self):
        wizard = self
        return [
            ('map_operator_ref', wizard.map_operator_ref),
            ('map_client_name', wizard.map_client_name),
            ('map_installation_address',
             wizard.map_installation_address),
            ('map_act_type_code', wizard.map_act_type_code),
            ('map_planned_datetime', wizard.map_planned_datetime),
        ]

    def _validate_structure(self, headers, data_rows):
        missing = []
        for field_name, column in self._required_mappings():
            column_name = normalize_ref(column)
            if not column_name:
                missing.append(field_name)
            elif column_name not in headers:
                missing.append('%s (%s)' % (field_name, column_name))
        if missing:
            raise UserError(_(
                'Colonnes mappées obligatoires absentes des '
                'en-têtes du fichier : %(items)s.',
                items=', '.join(missing)))
        if len(data_rows) > MAX_IMPORT_LINES:
            raise UserError(_(
                'Fichier trop volumineux : %(count)s lignes de '
                'données, limite V1 de %(limit)s lignes.',
                count=len(data_rows), limit=MAX_IMPORT_LINES))

    def action_preview(self):
        self.ensure_one()
        headers, data_rows = self._parse_csv()
        self._validate_structure(headers, data_rows)
        self.write({
            'preview_headers': ','.join(headers),
            'preview_line_count': len(data_rows),
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import CSV des ordres FTTH'),
            'res_model': 'ftth.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
        }

    # ------------------------------------------------------------------
    # Import ligne par ligne (§11.3) : savepoint par ligne
    # ------------------------------------------------------------------
    def _parse_planned(self, value):
        value = normalize_ref(value)
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        return False

    def action_import(self):
        self.ensure_one()
        headers, data_rows = self._parse_csv()
        self._validate_structure(headers, data_rows)
        header_index = {}
        for position, header in enumerate(headers):
            header_index.setdefault(header, position)

        def cell_value(row, map_field_value):
            column = normalize_ref(map_field_value)
            if not column:
                return ''
            position = header_index.get(column)
            if position is None or position >= len(row):
                return ''
            return (row[position] or '').strip()

        company = self.company_id
        donor = self.partner_id
        errors = []
        created_ids = []
        seen_refs = set()

        for offset, row in enumerate(data_rows):
            line_number = offset + 2  # en-tête = ligne 1
            try:
                operator_ref = cell_value(row, self.map_operator_ref)
                client_name = cell_value(row, self.map_client_name)
                client_phone = cell_value(
                    row, self.map_client_phone)
                address = cell_value(
                    row, self.map_installation_address)
                act_code = normalize_ref(
                    cell_value(row, self.map_act_type_code))
                planned_raw = cell_value(
                    row, self.map_planned_datetime)
                user_name = cell_value(row, self.map_user_name)
                notes = cell_value(row, self.map_notes)

                empty = []
                if not operator_ref:
                    empty.append('operator_ref')
                if not client_name:
                    empty.append('client_name')
                if not address:
                    empty.append('installation_address')
                if not act_code:
                    empty.append('act_type_code')
                if not planned_raw:
                    empty.append('planned_datetime')
                if empty:
                    raise UserError(_(
                        'Champ(s) obligatoire(s) vide(s) : '
                        '%(items)s', items=', '.join(empty)))

                if operator_ref in seen_refs:
                    raise UserError(_(
                        'référence déjà existante : « %(ref)s » '
                        'déjà rencontrée dans ce fichier.',
                        ref=operator_ref))
                seen_refs.add(operator_ref)
                duplicate = self.env['ftth.work.order'].search([
                    ('partner_id', '=', donor.id),
                    ('operator_ref', '=', operator_ref),
                    ('company_id', '=', company.id),
                ], limit=1)
                if duplicate:
                    raise UserError(_(
                        'référence déjà existante : « %(ref)s » '
                        'existe déjà pour ce donneur d\'ordre.',
                        ref=operator_ref))

                clients = self.env['res.partner'].search([
                    ('name', '=', client_name),
                    ('company_id', '=', company.id),
                    ('active', '=', True),
                ])
                if len(clients) > 1:
                    raise UserError(_(
                        'client ambigu : %(count)s partenaires '
                        'actifs portent exactement le nom '
                        '« %(name)s ».',
                        count=len(clients), name=client_name))

                rate = self.env['ftth.act.rate'].search([
                    ('partner_id', '=', donor.id),
                    ('act_type_code', '=', act_code),
                    ('company_id', '=', company.id),
                    ('active', '=', True),
                ], limit=1, order='id')
                if not rate:
                    raise UserError(_(
                        'grille introuvable pour le code d\'acte '
                        '« %(code)s » (donneur, société, active).',
                        code=act_code))

                planned = self._parse_planned(planned_raw)
                if not planned:
                    raise UserError(_(
                        'format de date invalide : « %(value)s » '
                        '(attendu %Y-%m-%d %H:%M:%S ou %Y-%m-%d).',
                        value=planned_raw))

                technician = self.env['res.users']
                if normalize_ref(self.map_user_name) and user_name:
                    technician = self.env['res.users'].search([
                        ('name', '=', user_name),
                        ('active', '=', True),
                    ], limit=1, order='id')
                    if not technician:
                        raise UserError(_(
                            'technicien introuvable : aucun '
                            'utilisateur actif nommé « %(name)s ».',
                            name=user_name))

                # Savepoint par ligne : toute exception annule
                # uniquement cette ligne (partenaire créé compris).
                with self.env.cr.savepoint():
                    if clients:
                        client = clients
                    elif client_phone:
                        client = self.env['res.partner'].create({
                            'name': client_name,
                            'is_company': True,
                            'company_id': company.id,
                            'phone': client_phone,
                        })
                    else:
                        client = self.env['res.partner'].create({
                            'name': client_name,
                            'is_company': True,
                            'company_id': company.id,
                        })
                    order = self.env['ftth.work.order'].create({
                        'operator_ref': operator_ref,
                        'partner_id': donor.id,
                        'client_partner_id': client.id,
                        'installation_address': address,
                        'act_rate_id': rate.id,
                        'user_id': technician.id or False,
                        'responsible_id': self.env.user.id,
                        'planned_datetime': planned,
                        'state': 'draft',
                        'attempt_number': 1,
                        'notes': notes or False,
                        'company_id': company.id,
                    })
                created_ids.append(order.id)
            except Exception as exc:  # atomicité par ligne (§11.3)
                errors.append('Ligne %d: %s' % (line_number, exc))
                continue

        self.write({
            'imported_count': len(created_ids),
            'error_count': len(errors),
            'error_report': '\n'.join(errors) or False,
            'preview_line_count': len(data_rows),
            'created_order_ids': [Command.set(created_ids)],
        })
        if not errors:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Ordres de travail FTTH'),
                'res_model': 'ftth.work.order',
                'domain': [('id', 'in', created_ids)],
                'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')],
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import CSV des ordres FTTH'),
            'res_model': 'ftth.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
        }

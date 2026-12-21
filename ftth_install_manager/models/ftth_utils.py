# -*- coding: utf-8 -*-
"""Helpers partagés du backend FTTH Install Manager.

Aucun modèle n'est défini ici : uniquement des fonctions utilisées
par les ``create()`` / ``write()`` / ``unlink()`` des modèles métier
(normalisation ``strip()`` des références/codes, gardes d'unicité
pré-création, contrôle d'accès avant les gardes métier, héritage de
``company_id`` sur les lignes liées, création idempotente
d'activités de relance, libellés figés de la gate de complétude).
"""

from odoo import _
from odoo.exceptions import AccessError

GROUP_TECHNICIAN = 'ftth_install_manager.group_technician'
GROUP_MANAGER = 'ftth_install_manager.group_manager'

# Libellés figés des manques de la gate de complétude (spec §8.3).
LABEL_ONT_SERIAL = 'numéro de série ONT'
LABEL_FIBERS = 'fibres soudées'
LABEL_POWER = 'mesure de puissance'
LABEL_ATTENUATION = "mesure d'atténuation"
LABEL_PHOTO = 'photo'
LABEL_SIGNATURE = 'signature'
LABEL_FAILURE_REASON = "motif d'échec"


def normalize_ref(value):
    """Normalise une référence/code : ``strip()`` uniquement (spec §5.2)."""
    if not value:
        return ''
    return str(value).strip()


def ref_id(value):
    """Extrait l'id entier d'une valeur Many2one de ``vals``.

    Accepte un entier, un enregistrement ou ``False``/``None``. Les
    commandes x2many (tuples) ne sont pas des références simples et
    donnent ``False``.
    """
    if not value:
        return False
    if isinstance(value, int):
        return value
    if hasattr(value, 'id'):
        return value.id or False
    return False


def check_access_guard(recordset, operation):
    """Contrôle d'accès avant les gardes métier de ``unlink``.

    ``check_access`` (droits + règles) est la méthode des versions
    18/19/20 ; repli sur l'ancien couple ``check_access_rights`` +
    ``check_access_rule`` si la méthode est absente.
    """
    check = getattr(recordset, 'check_access', None)
    if check:
        check(operation)
    else:  # pragma: no cover - repli anciennes versions
        recordset.check_access_rights(operation)
        recordset.check_access_rule(operation)


def is_manager(env):
    """Vrai si l'utilisateur courant est manager FTTH (ou superuser)."""
    return bool(env.su or env.user.has_group(GROUP_MANAGER))


def require_manager(env):
    """Gate groupe manager pour les actions réservées au bureau."""
    if not is_manager(env):
        raise AccessError(_(
            'Cette action est réservée au groupe '
            '« Responsable FTTH » '
            '(validation bureau, facturation, reprise, annulation).'))


def inherit_company_id(env, vals_list, parent_field, parent_model):
    """Hérite ``company_id`` depuis le parent quand il est vide.

    Les lignes portent un ``company_id`` related stocké non requis —
    un NOT NULL casserait les insertions imbriquées — rempli ici
    depuis l'enregistrement parent référencé par ``parent_field``.
    """
    parent_ids = {
        vals.get(parent_field) for vals in vals_list if vals.get(parent_field)
    }
    if not parent_ids:
        return
    parents = env[parent_model].browse(sorted(parent_ids))
    company_by_parent = {
        parent.id: parent.company_id.id for parent in parents}
    for vals in vals_list:
        if not vals.get('company_id') and vals.get(parent_field):
            company_id = company_by_parent.get(vals[parent_field])
            if company_id:
                vals['company_id'] = company_id


def schedule_open_activity(record, summary, date_deadline, user_id=None,
                           note=None):
    """Crée une activité si aucune activité ouverte de même résumé
    exact n'existe déjà sur l'enregistrement (anti-doublon cron).

    Ouverte = ``date_done`` vide (spec §12.2). Retourne ``True`` si
    l'activité a été créée. Aucun ``company_id`` n'est posé : le
    modèle ``mail.activity`` n'en porte pas.
    """
    record.ensure_one()
    activity_model = record.env['mail.activity']
    domain = [
        ('res_model', '=', record._name),
        ('res_id', '=', record.id),
        ('summary', '=', summary),
    ]
    if 'date_done' in activity_model._fields:
        domain.append(('date_done', '=', False))
    elif 'active' in activity_model._fields:
        domain.append(('active', '=', True))
    if activity_model.search(domain, limit=1):
        return False
    activity_type = record.env.ref(
        'mail.mail_activity_data_todo', raise_if_not_found=False)
    if not activity_type:
        return False
    kwargs = {
        'date_deadline': date_deadline,
        'summary': summary,
    }
    if note:
        kwargs['note'] = note
    if user_id:
        kwargs['user_id'] = user_id
    # activity_schedule() attend l'XMLID du type d'activité sur 18+,
    # pas l'id entier.
    xmlid = getattr(activity_type, 'xml_id', False)
    if xmlid:
        record.activity_schedule(xmlid, **kwargs)
    else:  # pragma: no cover - type personnalisé sans xmlid
        values = dict(kwargs)
        values.update({
            'res_model': record._name,
            'res_model_id': record.env['ir.model']._get_id(record._name),
            'res_id': record.id,
            'activity_type_id': activity_type.id,
        })
        activity_model.create(values)
    return True


def report_missing_labels(report, force_success=False):
    """Liste des manques de complétude d'un rapport (spec §8.2/§8.3).

    ``force_success=True`` évalue les critères d'un succès même si
    ``result='failure'`` (gate de validation d'un ordre ``completed``).
    Une mesure à 0.0 compte comme non renseignée (écart E8).
    Le rapport doit être lu après ``invalidate_recordset`` sur les
    m2m photos par l'appelant quand il vient d'être modifié.
    """
    missing = []
    if not force_success and report.result == 'failure':
        if not report.failure_reason_id:
            missing.append(LABEL_FAILURE_REASON)
        return missing
    order = report.work_order_id
    rate = order.act_rate_id if order else report.env['ftth.act.rate']
    if not normalize_ref(report.ont_serial):
        missing.append(LABEL_ONT_SERIAL)
    if (report.fibers_spliced or 0) < 1:
        missing.append(LABEL_FIBERS)
    if rate and rate.require_measure:
        if not report.power_dbm:
            missing.append(LABEL_POWER)
        if not report.attenuation_db:
            missing.append(LABEL_ATTENUATION)
    if rate and rate.require_photo and not report.photo_attachment_ids:
        missing.append(LABEL_PHOTO)
    if rate and rate.require_signature:
        if not normalize_ref(report.client_signatory_name) \
                or not report.signed_date:
            missing.append(LABEL_SIGNATURE)
    return missing


def missing_message(missing):
    """Message UserError figé listant les manques par nom français."""
    return _('Rapport incomplet : il manque %(items)s.',
             items=', '.join(missing))

# -*- coding: utf-8 -*-
"""Helpers partagés du backend UCO Grease Collection Manager.

Aucun modèle n'est défini ici : uniquement des fonctions utilisées par
les ``create()`` / ``write()`` / ``unlink()`` des modèles métier
(normalisation des codes, gardes d'unicité pré-création, contrôle
d'accès avant les gardes métier, héritage de ``company_id``, création
idempotente d'activités d'alerte, résolution journal/compte des
brouillons ``account.move``).
"""

from odoo import _
from odoo.exceptions import AccessError, ValidationError

GROUP_MANAGER = 'uco_grease_collection_manager.group_uco_manager'


def normalize_code(value):
    """Normalise un code : trim + majuscules (comparaisons d'unicité)."""
    if not value:
        return ''
    return str(value).strip().upper()


def normalize_location(value):
    """Normalise un emplacement de bac à graisse : trim uniquement."""
    if not value:
        return ''
    return str(value).strip()


def assign_sequences(env, vals_list, field_name, sequence_code):
    """Affecte la séquence aux vals dépourvues du champ numéro.

    À appeler en tête de ``create()``, avant les gardes d'unicité (la
    garde s'applique uniformément, y compris aux codes séquentiels).
    """
    for vals in vals_list:
        if not vals.get(field_name):
            vals[field_name] = env['ir.sequence'].next_by_code(
                sequence_code)


def check_code_uniqueness(env, model_name, field_name, vals_list,
                          company_field='company_id', mutate=True,
                          exclude_ids=()):
    """Garde pré-création d'unicité (valeur normalisée, par société).

    Lève ``ValidationError`` avant ``super().create()`` en cas de
    doublon intra-lot ou contre la base. La comparaison en base se
    fait par balayage ORM des enregistrements des sociétés concernées
    comparés en Python après normalisation : aucun domaine ``ilike``
    sur une valeur saisissable pouvant contenir ``%`` ou ``_``.
    ``mutate=False`` conserve la valeur d'origine (ex. ``name`` de
    contrat) tout en comparant en majuscules.
    """
    seen = {}
    normalized_by_company = {}
    for vals in vals_list:
        code = normalize_code(vals.get(field_name))
        if not code:
            continue
        if mutate:
            vals[field_name] = code
        company_id = vals.get(company_field) or env.company.id
        key = (code, company_id)
        if key in seen:
            raise ValidationError(_(
                'Valeur « %(code)s » en doublon dans le lot de '
                'création pour cette société.',
                code=vals.get(field_name) or code))
        seen[key] = True
        normalized_by_company.setdefault(company_id, set()).add(code)
    if not normalized_by_company:
        return
    domain = [(company_field, 'in', list(normalized_by_company.keys()))]
    if exclude_ids:
        domain.append(('id', 'not in', list(exclude_ids)))
    records = env[model_name].with_context(active_test=False).search(
        domain)
    for record in records:
        wanted = normalized_by_company.get(record[company_field].id
                                           if record[company_field]
                                           else env.company.id)
        if wanted and normalize_code(record[field_name]) in wanted:
            raise ValidationError(_(
                'Un enregistrement porte déjà la valeur « %(code)s » '
                'dans cette société.',
                code=record[field_name]))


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


def require_manager(env):
    """Gate groupe manager pour les actions réservées (validation...)."""
    if not env.user.has_group(GROUP_MANAGER):
        raise AccessError(_(
            'Cette action est réservée au groupe '
            '« Collecte UCO — Manager » '
            '(validation dépôt, cuves, ventes, suppressions).'))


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
    """Crée une activité d'alerte si aucune activité ouverte de même
    résumé exact n'existe déjà sur l'enregistrement (anti-doublon).

    Retourne ``True`` si l'activité a été créée. Aucun ``company_id``
    n'est posé : le modèle ``mail.activity`` n'en porte pas.
    """
    record.ensure_one()
    existing = record.env['mail.activity'].search([
        ('res_model', '=', record._name),
        ('res_id', '=', record.id),
        ('summary', '=', summary),
        ('date_done', '=', False),
    ], limit=1)
    if existing:
        return False
    activity_type = record.env.ref(
        'mail.mail_activity_data_todo', raise_if_not_found=False)
    if not activity_type:
        activity_type = record.env['mail.activity.type'].search(
            [], limit=1, order='id')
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
    # activity_schedule() expects an activity-type XMLID (18+), not
    # the integer id — passing the id makes it resolve 4 as an xmlid.
    xmlid = getattr(activity_type, 'xml_id', False)
    if xmlid:
        record.activity_schedule(xmlid, **kwargs)
    else:  # custom type without xmlid: create the activity directly
        values = dict(kwargs)
        model_rec = record.env['ir.model'].search(
            [('model', '=', record._name)], limit=1)
        values.update({
            'res_model': record._name,
            'res_model_id': model_rec.id,
            'res_id': record.id,
            'activity_type_id': activity_type.id,
        })
        record.env['mail.activity'].create(values)
    return True


def get_journal(env, journal_type, company):
    """Premier journal de la société du type demandé (brouillons)."""
    return env['account.journal'].search([
        ('type', '=', journal_type),
        ('company_id', '=', company.id),
    ], limit=1, order='id')


def get_product_account(env, product, company, kind):
    """Compte comptable d'une ligne de brouillon.

    ``kind='expense'`` (achat fournisseur) ou ``'income'`` (vente /
    service) : propriété du produit pour la société, sinon premier
    compte de la société du type correspondant. Recordset vide si
    rien n'existe (l'appelant lève alors une erreur bloquante).
    """
    field_name = ('property_account_expense_id' if kind == 'expense'
                  else 'property_account_income_id')
    account_type = 'expense' if kind == 'expense' else 'income'
    account = env['account.account']
    if product:
        product_company = product.with_company(company)
        if field_name in product._fields:
            account = product_company[field_name]
        if not account and product.product_tmpl_id:
            template = product.product_tmpl_id.with_company(company)
            if field_name in template._fields:
                account = template[field_name]
    if not account:
        account = env['account.account'].search([
            ('company_ids', 'in', [company.id]),
            ('account_type', '=', account_type),
        ], limit=1, order='code, id')
    return account

# -*- coding: utf-8 -*-
"""Helpers partagés du backend Holiday Lighting Manager.

Aucun modèle n'est défini ici : uniquement des fonctions utilitaires
utilisées par les ``create()`` / ``write()`` / ``unlink()`` des modèles
métier (gardes pré-création de codes uniques, contrôle d'accès avant les
gardes métier, héritage de ``company_id`` sur les lignes).
"""

from odoo import _
from odoo.exceptions import ValidationError


def normalize_code(value):
    """Normalise un code/nom séquentiel pour les comparaisons d'unicité."""
    return (value or '').strip().upper()


def assign_sequences(env, vals_list, field_name, sequence_code):
    """Affecte la séquence aux valeurs dépourvues du champ code/nom.

    À appeler en tête de ``create()``, avant les gardes de doublon
    (standard maison : la garde s'applique uniformément, y compris aux
    codes produits par la séquence).
    """
    for vals in vals_list:
        if not vals.get(field_name):
            vals[field_name] = env['ir.sequence'].next_by_code(sequence_code)


def check_code_uniqueness(env, model_name, field_name, vals_list):
    """Garde pré-création d'unicité (code normalisé, par société).

    Lève ``ValidationError`` avant tout ``super().create()`` pour les
    doublons intra-lot et les doublons contre la base. La comparaison en
    base se fait par balayage ORM des codes de la société comparés en
    Python (volumes V1 faibles) : aucun domaine ``ilike`` sur un code
    saisissable pouvant contenir ``%``/``_``.
    """
    seen = {}
    normalized_by_company = {}
    for vals in vals_list:
        code = normalize_code(vals.get(field_name))
        if not code:
            continue
        vals[field_name] = code
        company_id = vals.get('company_id') or env.company.id
        key = (code, company_id)
        if key in seen:
            raise ValidationError(_(
                'Code « %(code)s » en doublon dans le lot de création '
                'pour cette société.', code=code))
        seen[key] = True
        normalized_by_company.setdefault(company_id, set()).add(code)
    if not normalized_by_company:
        return
    records = env[model_name].with_context(active_test=False).search([
        ('company_id', 'in', list(normalized_by_company.keys())),
    ])
    for record in records:
        wanted = normalized_by_company.get(record.company_id.id)
        if wanted and normalize_code(record[field_name]) in wanted:
            raise ValidationError(_(
                'Un enregistrement porte déjà le code « %(code)s » dans '
                'cette société.', code=record[field_name]))


def check_access_guard(recordset, operation):
    """Contrôle d'accès avant les gardes métier de ``write``/``unlink``.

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


def inherit_company_id(env, vals_list, parent_field, parent_model):
    """Hérite ``company_id`` depuis le parent pour les lignes enfants.

    Les lignes portent un ``company_id`` direct non requis (un NOT NULL
    casserait les insertions imbriquées) rempli ici depuis l'enregistre-
    ment parent référencé par ``parent_field``.
    """
    parent_ids = {
        vals.get(parent_field) for vals in vals_list if vals.get(parent_field)
    }
    if not parent_ids:
        return
    parents = env[parent_model].browse(sorted(parent_ids))
    company_by_parent = {parent.id: parent.company_id.id for parent in parents}
    for vals in vals_list:
        if not vals.get('company_id') and vals.get(parent_field):
            company_id = company_by_parent.get(vals[parent_field])
            if company_id:
                vals['company_id'] = company_id

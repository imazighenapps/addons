# -*- coding: utf-8 -*-
"""Shared helpers for Concrete Pump Manager.

Resource locking, booking anti-overlap checks and activity scheduling
are used by several models; they live here so the guards in
``create()``/``write()`` (which must run *before* ``super()``) and the
``@api.constrains`` double layer share exactly the same logic.
"""
from odoo import _, fields
from odoo.exceptions import ValidationError


def ref_id(value):
    """Extract a record id from a create/write value.

    Accepts plain ids, recordsets and x2many command tuples such as
    ``(6, 0, [id])`` / ``(4, id)`` that ORM callers may supply.
    """
    if not value:
        return False
    if isinstance(value, (list, tuple)):
        return value[1] if len(value) > 1 else False
    return getattr(value, 'id', value)


def to_datetime(value):
    """Normalise a datetime-ish value (datetime, string or False)."""
    if not value:
        return False
    return fields.Datetime.to_datetime(value)


# Tables that may be locked by ``lock_resource_row``.  Whitelisted so
# the (parameterised) raw SQL below can never be steered by caller
# input beyond these two resource tables.
_LOCKABLE_TABLES = ('concrete_pump', 'res_users')


def lock_resource_rows(env, pump_ids=(), operator_ids=()):
    """Lock pump/operator rows FOR UPDATE, in a stable order.

    Serialises concurrent anti-overlap guards on the same resource:
    a second transaction waits here until the first one commits, so
    the subsequent availability search sees its bookings.

    Raw SQL is used because there is no portable ORM locking API
    across 18/19 (18's ``with_for_update`` recordset flag was removed
    in 19 in favour of a private method).  The only interpolated
    value is the whitelisted table name; ids are bound parameters.
    ``env.flush_all()`` runs first so pending writes are visible to
    (and consistent with) the locking SELECT, per house rules.
    """
    pumps = sorted({pid for pid in pump_ids if pid})
    operators = sorted({oid for oid in operator_ids if oid})
    if not pumps and not operators:
        return
    env.flush_all()
    for table, ids in (('concrete_pump', pumps), ('res_users', operators)):
        assert table in _LOCKABLE_TABLES
        for res_id in ids:
            env.cr.execute(
                "SELECT id FROM %s WHERE id = %%s FOR UPDATE" % table,
                (res_id,))


def intervals_overlap(start_a, end_a, start_b, end_b):
    """Semi-open interval test: [start, end) — touching is allowed."""
    return start_a < end_b and start_b < end_a


def check_booking_overlaps(env, candidates):
    """Reject overlapping confirmed bookings (spec §4.4).

    ``candidates`` is a list of dicts with ``scheduled_start`` /
    ``scheduled_end`` (datetimes), ``pump_id``, ``operator_id``,
    ``exclude_ids`` (tuple of booking ids already in DB to ignore)
    and an optional human ``label``.  Checks run against the
    database (confirmed bookings of the same pump / operator) and
    pairwise inside the candidate batch itself.

    The database search runs in sudo: it is an *existence* control
    only, and the per-group record rules (own-bookings visibility
    for operators) must never hide a conflicting booking from the
    guard.  No record data leaves this function except the
    conflicting booking's reference in the error message, which the
    specification explicitly requires.
    """
    confirmed = [c for c in candidates if c.get('scheduled_start')
                 and c.get('scheduled_end')
                 and (c.get('pump_id') or c.get('operator_id'))]
    if not confirmed:
        return
    lock_resource_rows(
        env,
        pump_ids=[c.get('pump_id') for c in confirmed],
        operator_ids=[c.get('operator_id') for c in confirmed])
    booking_model = env['concrete.booking']
    for candidate in confirmed:
        start = candidate['scheduled_start']
        end = candidate['scheduled_end']
        label = candidate.get('label') or _('ce booking')
        domain = [
            ('state', '=', 'confirmed'),
            ('scheduled_start', '<', end),
            ('scheduled_end', '>', start),
        ]
        exclude_ids = tuple(candidate.get('exclude_ids') or ())
        if exclude_ids:
            domain.append(('id', 'not in', exclude_ids))
        if candidate.get('pump_id'):
            conflict = booking_model.sudo().search(
                domain + [('pump_id', '=', candidate['pump_id'])],
                limit=1)
            if conflict:
                raise ValidationError(_(
                    'Chevauchement pour la pompe %(pump)s : '
                    '%(label)s (%(start)s → %(end)s) entre en conflit '
                    'avec le booking confirmé %(other)s '
                    '(%(ostart)s → %(oend)s).',
                    pump=conflict.pump_id.name or '?',
                    label=label,
                    start=fields.Datetime.to_string(start),
                    end=fields.Datetime.to_string(end),
                    other=conflict.name,
                    ostart=fields.Datetime.to_string(
                        conflict.scheduled_start),
                    oend=fields.Datetime.to_string(
                        conflict.scheduled_end)))
        if candidate.get('operator_id'):
            conflict = booking_model.sudo().search(
                domain + [('operator_id', '=', candidate['operator_id'])],
                limit=1)
            if conflict:
                raise ValidationError(_(
                    'Chevauchement pour l\'opérateur %(operator)s : '
                    '%(label)s (%(start)s → %(end)s) entre en conflit '
                    'avec le booking confirmé %(other)s '
                    '(%(ostart)s → %(oend)s).',
                    operator=conflict.operator_id.name or '?',
                    label=label,
                    start=fields.Datetime.to_string(start),
                    end=fields.Datetime.to_string(end),
                    other=conflict.name,
                    ostart=fields.Datetime.to_string(
                        conflict.scheduled_start),
                    oend=fields.Datetime.to_string(
                        conflict.scheduled_end)))
    # Intra-batch pairs (same vals list / same write): the rows are
    # not in the database yet, or are excluded from the search above.
    for index, first in enumerate(confirmed):
        for second in confirmed[index + 1:]:
            if not intervals_overlap(
                    first['scheduled_start'], first['scheduled_end'],
                    second['scheduled_start'], second['scheduled_end']):
                continue
            if first.get('pump_id') and first['pump_id'] \
                    == second.get('pump_id'):
                raise ValidationError(_(
                    'Chevauchement dans le même lot pour la pompe '
                    '%(pump)s : %(first)s et %(second)s se recouvrent.',
                    pump=env['concrete.pump'].browse(
                        first['pump_id']).name or '?',
                    first=first.get('label') or _('un booking'),
                    second=second.get('label') or _('un booking')))
            if first.get('operator_id') and first['operator_id'] \
                    == second.get('operator_id'):
                raise ValidationError(_(
                    'Chevauchement dans le même lot pour l\'opérateur '
                    '%(operator)s : %(first)s et %(second)s se '
                    'recouvrent.',
                    operator=env['res.users'].browse(
                        first['operator_id']).name or '?',
                    first=first.get('label') or _('un booking'),
                    second=second.get('label') or _('un booking')))


def schedule_activity(env, res_model, res_id, summary, note, user_id,
                      deadline):
    """Create a todo activity unless an open one with the exact same
    summary already exists on the record (cron anti-duplication).

    Returns True when an activity was created.  "Open" means the
    activity is still active: ``mail.activity.state`` is a compute
    derived from ``active``/deadline, so filtering on ``active``
    excludes done/cancelled (archived) activities on 18 and 19.
    """
    activity_model = env['mail.activity']
    fields_map = activity_model._fields
    todo_type = env.ref('mail.mail_activity_data_todo',
                        raise_if_not_found=False)
    # res_model_id is the real Many2one; res_model is a stored
    # related of it on 18/19 — always write/search res_model_id
    # when present, or the related stays empty and the database
    # CHECK on (res_model, res_id) rejects the INSERT.
    use_model_id = 'res_model_id' in fields_map
    domain = [('res_id', '=', res_id),
              ('summary', '=', summary),
              ('active', '=', True)]
    if use_model_id:
        domain.append(('res_model_id', '=',
                       env['ir.model']._get_id(res_model)))
    else:
        domain.append(('res_model', '=', res_model))
    if todo_type:
        domain.append(('activity_type_id', '=', todo_type.id))
    if activity_model.search(domain, limit=1):
        return False
    vals = {
        'summary': summary,
        'note': note,
        'date_deadline': deadline,
        'user_id': user_id or False,
        'res_id': res_id,
    }
    if todo_type:
        vals['activity_type_id'] = todo_type.id
    if use_model_id:
        vals['res_model_id'] = env['ir.model']._get_id(res_model)
    else:
        vals['res_model'] = res_model
    activity_model.create(vals)
    return True

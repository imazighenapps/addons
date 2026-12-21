# -*- coding: utf-8 -*-
from . import models


def post_init_hook(env):
    """Create the partial unique index for active placements.

    PostgreSQL does not accept a partial UNIQUE constraint as a table
    constraint, so the "one active placement per equipment" rule is
    enforced by this partial unique index (last-level guard).  The
    Python guard in restoration.placement produces the clean business
    message before this index is ever hit.
    """
    env.cr.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS "
        "restoration_placement_one_active_equipment_idx "
        "ON restoration_placement (equipment_id) "
        "WHERE state = 'active'"
    )

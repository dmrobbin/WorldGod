"""A bigger world for measuring: the same world with more people in it (docs/CPUS_G10.md, T15). A test and measuring tool, not content.

  multiply(world, factor)   every ordinary person is copied factor - 1 times, in the same region, with the same class, wealth and faction

A copy has a new id (`<id>~<n>`), no commitment, no home or workplace (the positions pass gives it one), and is never a leader (a
realm has one ruler). The coin they carry is counted as minted, so the ledger still balances. Nothing else is scaled: the map, the
stocks and the production stay as they are, so a big world is hungrier than a small one, and compare a big world with the level of detail
on against the same big world with it off, not against the small one.
"""
from __future__ import annotations

import copy


def multiply(world, factor: float) -> int:
    """Add copies of the world's people until it holds `factor` times as many (a whole number or a half). Returns how many were added."""
    originals = [n for n in sorted(world.npcs.values(), key=lambda n: n.id)
                 if not n.controlled_by and not n.temporary and "wild" not in n.tags and not n.away]
    want = int(round(len(originals) * (factor - 1)))
    added = 0
    while added < want:
        for npc in originals:
            if added >= want:
                break
            clone = copy.deepcopy(npc)
            clone.id = f"{npc.id}~{added}"
            clone.role, clone.heir = "member", ""
            clone.commit, clone.decide_offset = None, -1
            clone.home = clone.workplace = clone.home_kind = ""
            clone.site = clone.place = ""
            world.npcs[clone.id] = clone
            world.coin_minted += clone.wealth
            added += 1
    world.place_index = world.site_index = None
    return added

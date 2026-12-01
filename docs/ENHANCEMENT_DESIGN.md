# Enhancement and enchantment by commission

Status: decided with Daryl (smith skills change both the chance and the cost; the curve stays as it is).
Engine work is Yanagi's. Content numbers below are proposals until they're tested.

## Decisions

1. **Who does the work is set by class.** To enhance a piece, a buyer goes to a blacksmith in their region. To enchant a piece, they go to an enchanter. The crafter's class is the gate; the buyer's skills don't matter.
2. **The crafter's skills change the outcome.** A smith's passive skills improve both the chance an enhancement succeeds and the coin it costs.
3. **The curve stays.** The per-step chance and cost in `config.yaml` (`gear.enhancement`) don't change.
4. **One menu or two, as the engine allows.** A commission lists both options when they share the same crafter and hand-over. If not, they're two interactions.
5. **CPUs keep choosing the piece.** The player's choice goes through a hook beside the CPU choice.

## What the engine reads today

- `enhance_craft` (blacksmith, level 20) has `enhance_chance: 0.06`. The engine never reads it, so it does nothing.
- `can_enhance` and `can_enchant` gate on a skill whose `action` is `enhance` or `enchant`, not on the crafter's class.
- `enhance_cost` and `enhance_chance` read only the config, so no passive can change them.

## Engine work (for Yanagi)

1. **Chance.** `enhance_chance(content, enhancement)` becomes the config chance plus `passive_total(world, smith, "enhance_chance")`, capped at 1.0 (the smith is the crafter, not the buyer).
2. **Cost.** `enhance_cost` becomes the config cost times `(1 - passive_total(world, smith, "enhance_cost"))`, floored at 0.
3. **Gate.** `can_enhance` checks the crafter's class is `blacksmith` (or a class in a list in config). `can_enchant` checks for `enchanter`.
4. **Hooks.** A player's choice of piece and option goes through a chooser, the same way `mutation_chooser` works for monsters.

## Content (proposed numbers, to test)

- `enhance_craft` (blacksmith, level 20): keep `enhance_chance: 0.06`.
- Add `enhance_cost: 0.05` to `anvil_sense` (blacksmith, level 15): five per cent off each attempt.
- Add `enhance_chance: 0.04` and `enhance_cost: 0.04` to `master_anvil` (forgemaster, level 48).

These are proposals, not yet written into the skill files.

## Testing the numbers

`scratchpad/enhance_table.py` prints each step's chance, cost and expected coin, with or without a smith's bonuses, so a tweak can be checked before it goes in.

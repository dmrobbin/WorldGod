# Player hooks: what the player interface will need

Status: scouted, not built. Nothing here changes the code yet. Add to this list as new interactions come up.

"Exists" means the engine already has a hook the interface can call. "Auto" means the engine chooses for the CPU and no player hook exists yet. "Missing" means the engine has no hook, so one is needed.

## Combat

| Choice | Status | Where | Notes |
|---|---|---|---|
| Each turn: blow, ability (and its target), brace, retreat | Exists | `combat.fight(controllers=...)` | A controller returns `("ability", id, target)`, `("blow", target)`, `("brace",)` or `("retreat",)`. `play_server.py` already uses it for live matches. |
| Drink a potion in a fight | Missing | `combat.fight` | Potions are drunk automatically today (`potions_used`). The controller has no potion return value. |
| Retreat in a dungeon room | Missing | `expedition.run` | The room fights run without controllers, so a player can't choose to retreat. `can_flee` is already set per room. |

## Dungeons and parties

| Choice | Status | Where | Notes |
|---|---|---|---|
| Which dungeon to enter, and who goes | Auto | `adventuring._choose_party` | The guild picks the highest rank with a fit party. A player needs a way to pick the dungeon and the members. |
| Keep or sell each piece of loot | Auto | `adventuring.sell_loot` | Sold automatically. A player may want to keep items. |
| Open a chest or leave it | Auto | `chests.py` | Chests open when their room is cleared. A player may want to skip one. |
| Use a camp kit, or skip the safe room | Auto | `expedition.rest_in_safe_room` | Used automatically. |

## Gear and crafting

| Choice | Status | Where | Notes |
|---|---|---|---|
| Choose the crafter (a smith or enchanter in the region) | Auto | `agents` (`smith_in_region`, `enchanter_in_region`) | The first match is picked. A player needs to choose. |
| Choose the piece of gear to enhance or enchant | Auto | `gear.commission_item`, `commission_enchant_item` | The highest-value piece is picked. Needs a chooser. |
| Choose enhancement or enchantment, and the essence grade | Missing | `rules.py` | Only the action exists. No option picker. |
| Pay the commission | Exists | `rules.py` (`commission` actions) | The cost is charged on the attempt. |

## Skills, spells and classes

| Choice | Status | Where | Notes |
|---|---|---|---|
| Choose a spell to learn with a spell-book pick | Exists | `progression.py` via `world.settings["spell_chooser"]` | Called as `chooser(world, person, spells, count)`. |
| Choose a spell focus | Exists | `builder.focus_spell`, `spells.focus_spell` | Used in the builder. |
| Choose one skill from a choice group (level 27 for the spellblade and troubadour groups) | Auto | `skills.learn` | Picked at random, seeded by the world, the person and the group. Groups today: `spellblade_27` (Storm Brand or Arcane Brand) and `troubadour_27` (Crowd Favour or Ballad of War). A player needs a chooser. |
| Change class (reclass) and accept the trainer's terms | Exists in builder | `builder.py` reclass | Only in the builder, not in the world. |
| Choose a class to take up | Exists | `reclass.py` (`class_to_take`), `learn_class` | At the guild desk: any class the character qualifies for, no trainer. A CPU is offered the same list (`train_with`) and the ordinary scoring picks. |

## Monsters

| Choice | Status | Where | Notes |
|---|---|---|---|
| Choose the mutation a monster grows | Exists | `world.settings["mutation_chooser"]` | Used by the monster builder. The CPU picks at random otherwise. |
| Choose a monster's upgrade after evolving | Exists | `monsters.grow_mutation` | The engine offers upgrades; the chooser hook covers it. |
| Feed a brood creature | Auto | `monsters.feed` | Food is spread automatically. |

## Goddesses and blessings

| Choice | Status | Where | Notes |
|---|---|---|---|
| Accept or refuse a blessing | Not planned | `goddess.py` | Goddesses act on people; the player isn't a goddess. Revisit if a player can be blessed. |

## Open questions

- Should the interface pause the world while a player decides, or only the fight?
- Which auto choices should stay automatic for CPUs but get a player override?
- Does a player keep the same chooser hooks for every mode (combat, dungeon, commission), or does each mode bring its own?

## Build status (T22, 2026-12-01)

Each hook above, marked against the session code as it stands.

| Hook | Built? | Where |
|---|---|---|
| Combat turn: blow, ability, brace, retreat | Built | `play_server` seat, `combat.fight(controllers=...)` |
| Drink a potion in a fight | Not built | No potion action in the controller |
| Retreat in a dungeon room | Not built | Dungeon rooms run without controllers |
| Choose the dungeon and the companions | Built | `session.dungeon_options`, `session.queue_enter` |
| Keep or sell loot | Not built | Auto in `adventuring.sell_loot` |
| Open or leave a chest | Not built | Auto in `chests.py` |
| Use a camp kit | Not built | Auto in `expedition.rest_in_safe_room` |
| Choose the crafter | Not built | Auto in `agents` |
| Choose the piece of gear | Not built | Auto in `gear.commission_item` |
| Choose enhancement or enchantment | Not built | Action only |
| Spell-book pick | Built | Pick prompts (`session._sync_pick_prompts`) |
| Spell focus | Built in the builder | `builder.focus_spell` |
| Skill choice group (level-up pick) | Built as a prompt | Pick prompts; the manual Choose button is not built |
| Reclass and trainer terms | Built in the builder | `builder.py`; not in the world |
| Choose a trainer | Not built | Auto in `rules.py` |
| Mutation the monster grows | Built | `mutation_chooser` in the monster builder |
| Monster upgrade after evolving | Built | Same chooser |
| Feed a brood creature | Not built | Auto in `monsters.feed` |
| Goddess blessings | Not planned | Goddesses act on people |

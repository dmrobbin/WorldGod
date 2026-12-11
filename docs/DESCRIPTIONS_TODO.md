# Descriptions to write (G8)

**Filled in 2026-12-10** (drafted by Claude at Daryl's request): sections 1, 2, 3, 5 and 6 are now in the content files, and section 7 is written in its table below, waiting to be moved into the page. The empty tables above section 7 are the original list.

Status: list by Thane, 2026-12-10. Daryl writes the words (G8 decision Q8). Every in-game text named here is **empty** until he fills it in; an empty text is simply not shown, and nothing breaks. Generated from the content on that date; the ids are the real ones, and "Where it shows" says which screen reads the text once it exists.

How to fill one in: write the sentence in the field named in each section's heading. Plain, second person, the System's voice, no numbers the config owns (use `{potion_heal}`-style placeholders from `help.py` PLACEHOLDERS where a number must appear). After editing, load the content once (`PYTHONPATH=src python -c "from pathlib import Path; from worldgod.content import load_content; load_content(Path('content'))"`) so a typo shows at once; the content tests check the rest.

## 1. Abilities (63 with no description of 125)

Field: `description:` on the ability in `content/abilities.yaml`. Where it shows: the fight screen's ability buttons (the combat view's `abilities[].description`, empty until written) and the Skills window. Order below: damage and heal abilities a new player meets first, then the rest.

| id | label | kind | mana | description |
|---|---|---|---|---|
| `fire_touch` | Fire Touch | damage | 1 |  |
| `frost_touch` | Frost Touch | damage | 1 |  |
| `lightning_touch` | Lightning Touch | damage | 1 |  |
| `challenge` | Challenge | damage | 2 |  |
| `dirty_trick` | Dirty Trick | damage | 2 |  |
| `fire_bolt` | Fire Bolt | damage | 2 |  |
| `frost_bolt` | Frost Bolt | damage | 2 |  |
| `holy_word` | Holy Word | damage | 2 |  |
| `lightning_bolt` | Lightning Bolt | damage | 2 |  |
| `mark_prey` | Mark Prey | damage | 2 |  |
| `pick_strike` | Pick Strike | damage | 2 |  |
| `pike_thrust` | Pike Thrust | damage | 2 |  |
| `pocket_sand` | Pocket Sand | damage | 2 |  |
| `pounce` | Pounce | damage | 2 |  |
| `quarry_shot` | Quarry Shot | damage | 2 |  |
| `quick_knife` | Quick Knife | damage | 2 |  |
| `raid_cut` | Raid Cut | damage | 2 |  |
| `rake` | Rake | damage | 2 |  |
| `scythe_swing` | Scythe Swing | damage | 2 |  |
| `shock_trap` | Shock Trap | damage | 2 |  |
| `shove` | Shove | damage | 2 |  |
| `venom_fang` | Venom Fang | damage | 2 |  |
| `ambush` | Ambush | damage | 3 |  |
| `constrict` | Constrict | damage | 3 |  |
| `fire_strike` | Fire Strike | damage | 3 |  |
| `firebolt` | Firebolt | damage | 3 |  |
| `frost_lance` | Frost Lance | damage | 3 |  |
| `frost_strike` | Frost Strike | damage | 3 |  |
| `garrote` | Garrote | damage | 3 |  |
| `hammer_strike` | Hammer Strike | damage | 3 |  |
| `hex` | Hex | damage | 3 |  |
| `lightning_strike` | Lightning Strike | damage | 3 |  |
| `power_strike` | Power Strike | damage | 3 |  |
| `shield_bash` | Shield Bash | damage | 3 |  |
| `smite` | Smite the Wicked | damage | 3 |  |
| `smoke_bomb` | Smoke Bomb | damage | 3 |  |
| `terrify` | Terrify | damage | 3 |  |
| `withering_word` | Withering Word | damage | 3 |  |
| `arcane_bolt` | Arcane Bolt | damage | 4 |  |
| `assassin_strike` | Assassin's Strike | damage | 4 |  |
| `crushing_shove` | Crushing Shove | damage | 4 |  |
| `death_roll` | Death Roll | damage | 4 |  |
| `dissonance` | Dissonance | damage | 4 |  |
| `fire_burst` | Fire Burst | damage | 4 |  |
| `firebolt_ii` | Firebolt II | damage | 4 |  |
| `frost_burst` | Frost Burst | damage | 4 |  |
| `frost_lance_ii` | Frost Lance II | damage | 4 |  |
| `grand_challenge` | Grand Challenge | damage | 4 |  |
| `lightning_burst` | Lightning Burst | damage | 4 |  |
| `master_strike` | Master's Strike | damage | 4 |  |
| `savage_leap` | Savage Leap | damage | 4 |  |
| `arcane_bolt_ii` | Arcane Bolt II | damage | 5 |  |
| `greater_hex` | Greater Hex | damage | 5 |  |
| `overcharge` | Overcharge | damage | 5 |  |
| `greater_arcane_bolt` | Greater Arcane Bolt | damage | 6 |  |
| `greater_firebolt` | Greater Firebolt | damage | 6 |  |
| `mark_for_death` | Mark for Death | damage | 6 |  |
| `soul_scorch` | Soul Scorch | damage | 8 |  |
| `venomous_hex` | Venomous Hex | damage | 9 |  |
| `poultice` | Poultice | heal | 2 |  |
| `mend` | Mend | heal | 3 |  |
| `benediction` | Benediction | heal | 5 |  |
| `mend_greater` | Mend Greater | heal | 5 |  |

## 2. Craft verbs (35 sharing one group line)

Field: `help:` on the action in `content/actions.yaml` (today they all show the one line in `content/help.yaml` `groups.craft`). Where it shows: the place screen's verb rows, the Help window's Commands list (`commands[].help`).

| id | verb | where it is done | help |
|---|---|---|---|
| `enhance` | Enhance {target} | here |  |
| `enchant` | Enchant {target} | here |  |
| `craft_weapon` | Forge iron weapons | smithy |  |
| `craft_mythril_weapon` | Forge mythril weapons | smithy |  |
| `craft_brood_weapon` | Forge brood-chitin weapons | smithy |  |
| `craft_light_weapon` | Forge iron daggers and short blades | smithy |  |
| `craft_armor` | Forge iron armour | smithy |  |
| `craft_mythril_armor` | Forge mythril armour | smithy |  |
| `craft_brood_armor` | Forge brood-chitin armour | smithy |  |
| `craft_light_armour` | Rivet light armour | smithy |  |
| `craft_shield` | Forge iron shields | smithy |  |
| `craft_helmet` | Forge iron helms | smithy |  |
| `craft_mythril_helmet` | Forge mythril helms | smithy |  |
| `craft_gauntlets` | Forge iron gauntlets | smithy |  |
| `craft_greaves` | Forge iron greaves | smithy |  |
| `craft_belt` | Forge iron belt buckles | smithy |  |
| `craft_boots` | Forge iron-shod boots | smithy |  |
| `craft_cloak` | Weave cloaks | workshop |  |
| `craft_staff` | Carve staves | workshop |  |
| `craft_orb` | Enchant orbs | workshop |  |
| `craft_robe` | Sew robes | workshop |  |
| `craft_ring` | Cut gem rings | workshop |  |
| `craft_bracelet` | Forge mythril bracelets | workshop |  |
| `craft_amulet` | Cut gem amulets | workshop |  |
| `craft_earring` | Cut gem earrings | workshop |  |
| `craft_pendant` | Forge mythril pendants | workshop |  |
| `brew_healing_potion` | Brew a healing potion | infirmary |  |
| `make_camp_kit` | Make camp kit for the road | workshop |  |
| `craft_brood_shield` | Forge brood-chitin shields | smithy |  |
| `craft_brood_gauntlets` | Forge brood-chitin gauntlets | smithy |  |
| `craft_brood_greaves` | Forge brood-chitin greaves | smithy |  |
| `craft_brood_boots` | Forge brood-chitin boots | smithy |  |
| `craft_brood_cloak` | Forge brood-hide capes | smithy |  |
| `craft_wool_belt` | Weave sashes and belts | workshop |  |
| `craft_wool_gauntlets` | Weave riding gloves | workshop |  |

## 3. Actions without any help (4)

Field: `help:` on the action in `content/actions.yaml`. They have no group line either, so the Help window shows an empty line. They are the trade verbs of a trader class.

| id | verb | group | help |
|---|---|---|---|
| `trade_grain` | Buy grain to carry | work |  |
| `trade_iron` | Buy iron to carry | work |  |
| `sell_held` | Sell goods to the locals | work |  |
| `travel_trade` | Take the caravan to {target} | work |  |

## 4. Services (10 in `content/places.yaml`, none with a description of its own)

A service is not a separate thing on screen: the player sees the action or intent behind it. So the line to write is the one in the right-hand column. The three placeholders have no action and are never shown, so they need no text unless they are built.

| service id | label | the text lives in | status |
|---|---|---|---|
| `enhance_gear` | Improve gear | `actions.yaml` `commission_enhance` `help:` | written (`help:` on the action) |
| `enchant_gear` | Enchant gear | `actions.yaml` `commission_enchant` `help:` | written (`help:` on the action) |
| `buy_potion` | Buy a healing potion | `actions.yaml` `buy_potion` `help:` | written (`help:` on the action) |
| `treat_wounds` | Treat wounds | `actions.yaml` `treat_wounds` `help:` | written (`help:` on the action) |
| `teach_class` | Learn a class | `actions.yaml` `train_with` `help:` | written (`help:` on the action) |
| `sleep_at_inn` | Rent a bed | `help.yaml` `intents.sleep_at_inn` | written |
| `log_off` | Stop playing here | `help.yaml` `intents.log_off` | written |
| `enlist_guild` | Join the guild | nowhere (no action: the guild's own work, never shown) | placeholder, nothing to write |
| `train_guild` | Train with the guild | nowhere (no action: the guild's own work, never shown) | placeholder, nothing to write |
| `sell_loot` | Sell loot | nowhere (no action: the guild's own work, never shown) | placeholder, nothing to write |

Two service rows show a blank price on the place screen (treat wounds, learn a class); their text could say how the price is worked out. That is a line in the same `help:` fields.

## 5. Glossary terms to add

Field: a new entry under `terms:` in `content/help.yaml` (`id`, `label`, `text`, optional `see`). Where it shows: the Help window's glossary, and the page's "what is this" links. The page uses these words and the glossary does not explain them:

| id (suggested) | label | where the player meets the word |
|---|---|---|
| `might` | Might | Status window, combat values |  |
| `dodge` | Dodge | Status window, combat values |  |
| `critical_chance` | Critical chance | Status window, combat values |  |
| `resistances` | Resistances | Status window, combat values |  |
| `levy` | Levy | the sheet (what the realm takes) |  |
| `hunt` | Hunt | the gate and wild fights |  |
| `stand_in` | Stand-in | logging off (the character stands in) |  |
| `slow` | Slow | the log and the fight screen (a slowed fighter) |  |
| `hurt_states` | Unhurt, hurt, bloodied | the fight screen's foe condition words |  |
| `reach` | Reach | a place name on the map |  |
| `zone` | Zone | the map and the dungeon list |  |
| `ward` | Ward | already a term: check it covers the sheet's use |  |

## 6. First-hour lines (6)

Field: `text:` of the matching entry under `first_hour:` in `content/help.yaml` (already there, text empty). The engine says each line once, at the moment shown. Written in the System's voice, short.

| id | where it shows | text |
|---|---|---|
| `welcome` | the start screen, above the Start a new game button |  |
| `begin` | the log, once, when the character is made: where and with what they start |  |
| `midnight` | the log, once, when the character is made: it is midnight and the shops open at 08:00 |  |
| `signed_on` | the log, once, after signing on at the guild hall |  |
| `companion_on_way` | the log, once, after the first companion is asked to come along |  |
| `after_first_clear` | the end of the result card, after the character's first cleared dungeon |  |

## 7. Page lines with no field yet (named so they are not lost)

These are drawn by the page, not read from content. Daryl can write them here; Lumi then moves them into content or the page.

| what | where it shows | text |
|---|---|---|
| Retreat (fight) | fight screen button: what it costs; a hunt loses nothing, a dungeon run is left | Not your day? Retreat and live to fight again. Leaving a hunt costs nothing; leaving a dungeon ends the run. |
| Drink a potion (fight) | fight screen button: how much it heals (`{potion_heal}`) | Running low? Drink a potion and win back {potion_heal} health. |
| Fight or retreat | dungeon room question | Danger fills the room. Will you stand and fight, or fall back while you can? |
| Open or skip the chests | dungeon room question | Treasure, or trouble? Open the chests or walk on by. |
| Use or keep the camp kit | dungeon room question | Time for a breather? Use your camp kit to win back health, or save the kit for later. Your mana returns either way. |
| Status words: slow, bloodied | the log and the fight screen | Slow: acts later and misses more. Bloodied: close to falling. |
| Settings row | More sheet: it says only "Your character" and omits Display | Your character and display |

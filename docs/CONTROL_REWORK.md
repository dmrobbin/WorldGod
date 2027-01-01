# Control rework (T51): plan

Status: BUILT (T53, 2026-12-31). Section 11 below records what was built and where it differs from the plan; the sections above are the plan as approved.
Written 2026-12-31. Several files this work touches hold uncommitted work from others (`combat.py`, `abilities.yaml`, `actions.yaml`, `monsters.yaml`, `mutations.yaml`, `wild.yaml`, `skills.yaml`, `spells.yaml`, `config.yaml`); the build waits until those are committed, or is agreed file by file.

## 0. The design in one screen (approved)

| Status | Today | After |
|---|---|---|
| Stun | loses the turn | **Stagger**: keeps the turn, acts last in the round, deals 25% less |
| Fear | braces, loses the turn | keeps the turn, but can only attack (basic attack) or defend, and deals less |
| Petrify | (does not exist) | **the one true turn-loser** (today's stun), and takes less damage (stone). New bird and serpent stages only |
| Freeze, shock, charm | lose the turn | still lose the turn, under the safety net |
| Safety net | none | after a fighter loses a turn to petrify, freeze, shock or charm it is **Steady** for its next turn: none of those four can land on it, so it cannot lose that turn too |

Cockatrice and Basilisk gaze (`petrifying_gaze`, "Petrify Glare") stay **rooted**. Nothing in the existing content becomes petrify.

## 1. Engine changes (`src/worldgod/combat.py`, plus the small spots named in section 6)

### 1.1 Statuses

- `STATUSES`: replace `stun` with `stagger`; add `petrify` and `steady`. Every key derived from `STATUSES` follows by itself: `stagger_on_hit`, `stagger_on_struck`, `stagger_resist`, `petrify_*` (gear loops over `STATUSES` at combat.py ~439 to 443, and `enchant_keys.py` accepts `<status>_on_hit|_on_struck|_resist`).
- `CONTROL` (the "controlled foe" set Will Breaker reads): `stun` becomes `stagger`; add `petrify`.
- `DEBUFFS`: `stun` becomes `stagger`; add `petrify`. `HARMFUL` is unchanged (see open question 4).
- `TURN_STATUSES`: add `steady`. (`petrify` is a plain status; `stagger` is a plain status with a turn count.)
- A new tuple `TURN_LOSERS = ("petrify", "freeze", "shock", "charm")`: the four the safety net covers.

### 1.2 Stagger

- **Acts last.** `_rank` (combat.py ~1172) already has a tier for `act_last`. A fighter that holds `stagger` sorts into tier 2, the same tier as `act_last`, by its own speed inside the tier. No new ordering code.
- **Takes effect at once.** The round's turn queue is built at the start of the round, so a stagger that lands on a fighter who has yet to act this round would change nothing until next round. So when a stagger lands on a fighter still in the queue (not the one acting), that fighter's pending entries are moved to the back of the queue. One small, RNG-free step in `_apply_status`'s caller (`inflict`/`strike`), so pins move only through fight outcomes, not through extra draws.
- **Deals 25% less.** Config `combat.stagger_damage: 0.25`. Applied beside `weaken` in both places the attacker's power is scaled (`_attack_scale` ~1003 and the direct `raw *= ... weaken` at ~1909): `scale *= 1 - stagger_damage` while the attacker holds `stagger`. Stacks multiplicatively with weaken. Covers basic attacks, skills and spells.
- **Countdown** is the holder's own turns, as for every status: a 1-turn stagger lasts through the holder's next turn, then ends. A stagger landed after the holder has acted this round therefore costs it its whole next turn (last in the order, 25% less).
- A stagger on a fighter who already holds one refreshes the turns (the existing rule for non-stacking statuses).
- The fight log line reads "X is staggered for N turns." (the generic line at ~2050 prints the status name; `stagger` gets an adjective table entry, see 6).

### 1.3 Fear

- The turn is no longer lost and no longer a brace. In the turn loop (~2850) the `_has(actor, "fear")` branch stops `continue`-ing. Instead the fighter takes its turn with its action set narrowed:
  - **CPU fighters** (foes and computer allies): the chosen action is replaced by a basic attack on its usual target, or a brace when the fighter is below 30% of its hit points. Its announced intent is replanned (same call that stunned foes use today).
  - **Player-seat fighters**: the action menu offers Attack and Defend (and leaves Retreat and Potion available, open question 2). Skills, spells and scrolls are greyed with the reason "Afraid".
- **Deals less damage.** Config `combat.fear_damage: 0.15`, applied the same way as stagger's. Recommendation 15% (rather than 20 or 25): a feared caster has already lost every spell, so a flat cut on top of that is small on the basic attack it still has.
- `no_fear` (Unbowed, Unshaken), Song of Courage and War Cry immunity, `fear_longer`, `fear_exposed`, `fear_on_break` (Hollow Armour) all keep working unchanged: they key on the status name.
- The tape's `afraid` turn action goes away: the turn event is then a `blow` or `brace`, and the fighter carries the `fear` status chip. `stunned` and `afraid` in `screen_combat.js` (~283, 284, 537) change to match (section 6).

### 1.4 Petrify

- Behaves as today's stun: the fighter loses the turn ("X is turned to stone and loses the turn."), plans are popped, `end_turn`, `replan`. Tape action `petrified` replaces `stunned`.
- **Takes 30% less damage while petrified.** Config `combat.petrify_taken: 0.30`. Applied where the target's `defending` share (`defend_share`) is applied (combat.py ~1119, ~1593 for the estimate, ~1650): one more multiplier on damage taken while the target holds `petrify`. So the player who breaks a Medusa's hold is not also the one who killed an ally who was stone.
- Duration 1 turn in all content planned for it. `petrify_longer` and a friend are not added now.
- Only reachable through new stage skills; Daryl reviews those skills before they are built (his instruction).

### 1.5 The safety net (Steady)

- **When it is granted.** When a fighter loses its turn to petrify, freeze, shock (the 25% roll came up), or charm, and at that moment none of those four still has turns left on it (see open question 1: a multi-turn freeze or charm is allowed to run its course first), it gains `steady` for 1 turn. The grant is placed just after `end_turn(actor)` in those four branches, so `steady` counts down at the end of the fighter's next real turn.
- **What it does.** `_apply_status` refuses `petrify`, `freeze`, `shock` and `charm` while the target holds `steady`. It is a new check beside the existing immunity check (the immunity records are `immune@...` keys with a `to` list; `steady` could simply be one such record, but a named status gives the UI a chip, "Steady", and gives the log a line). Stagger, fear, root, silence, blind and the rest still land.
- **Worst case.** One turn lost, one turn acted, one turn lost, and so on: no more than half a fighter's turns, and never two in a row. That is the bar for "cannot be chain-locked".
- **Log:** "X steadies." once, when it is granted (no line for each refused landing).
- A fighter that never lost a turn (a shock that did not come up, a charm broken by a hit) does not gain steady.
- `Frozen Time` (Cryosorcerer) is `airborne`, not freeze; unaffected.

### 1.6 Other engine touchpoints

| Place | Today | Change |
|---|---|---|
| `fire_sets` guards (~2744, 2810) | a Set holder that is stunned or afraid does not strike; an actor that is stunned, afraid or charmed is not caught | holder: `stun` becomes `petrify` and `fear` stays (a Set is a skill, which fear forbids; a staggered holder still strikes). Actor: `stun` becomes `petrify`; `fear` is dropped (a feared fighter acts, so it can be caught). Staggered fighters are caught as normal |
| Set blow (`set_stun`, ~2757) | stuns the caught foe; the foe then loses the turn | `set_stagger`: staggers the caught foe; the stagger moves it to the back of the queue |
| `rally_stun` (~2038) | each foe stunned rallies allies | `rally_stagger`: each foe staggered |
| `if_crit` (Headshot, Sentinel's Bash), `if_spent` (Titan's Crush), `chance` (Earthsplitter) | gate a `stun` effect | unchanged gates, effect becomes `stagger` |
| `immovable` (~737) | cannot be stunned while holding N Combo | cannot be staggered; petrify is not covered |
| `steadfast` (~440) | immunity to `stun` and `act_later` | immunity to `stagger` and `act_later` |
| `shock_stun` passive and `combat.shock_stun` config | the chance a shock costs the turn | unchanged in effect; text says "cost the turn" not "stun" (section 5) |
| `freeze_slowed` (Deep Chill), `shatter_point` consume, `freeze_longer` | unchanged | unchanged |
| `charm_hold`, `charm_longer` | unchanged | unchanged |
| `exposes` (`control_exposed`) | CONTROL list | follows CONTROL (stagger and petrify in, stun out) |
| `fear_on_break` | applies `fear` | unchanged |
| Den (`depths.explore.den.stun_turns`, explore.py ~468) | foes start `stun` for 2 turns | see open question 3: a new `asleep` status |
| Enemy intent (`enemy_intent`) | intent dropped when "stunned or afraid" | dropped only when petrified (or charmed, frozen, shocked as today); a feared foe's intent is rewritten to a basic attack, a staggered foe keeps its intent |
| Estimate cards (`calc_view`, intent `estimates`) | no status factor | a staggered or afraid attacker's estimate includes its damage cut |

### 1.7 Numbers in config (`combat:` section)

| Key | Value | Why |
|---|---|---|
| `stagger_damage` | 0.25 | Daryl's figure |
| `fear_damage` | 0.15 | fear also takes the skills; tune with the bar |
| `petrify_taken` | 0.30 | stone; tune with the bar |
| `steady_turns` | 1 | Daryl's rule |
| (existing) `shock_stun` | 0.25 | unchanged |

## 2. What is touched (counts)

| Where | Stun | Fear | Freeze, shock, charm | Notes |
|---|---|---|---|---|
| `abilities.yaml` (abilities) | 34 | 20 | 11 | text and effect status |
| `spells.yaml` | 3 spells (+ 1 immunity spell, Oathbound) | 3 (+ Hollow Armour's fear on break) | 7 | text and effect status |
| `skills.yaml` (class skills, class passives and monster stage skills that copy an ability's text) | 45 descriptions | 26 descriptions | 16 descriptions | text, plus the passives in 3.1; an active skill's effect lives in its ability |
| `actions.yaml` (skill-action copies) | 41 lines | 19 lines | - | text only |
| `monsters.yaml` (stage skill copies) | 24 lines | - | - | text only |
| `mutations.yaml` | 5 mutations | - | - | effect status |
| `gear.yaml`, `config.yaml` | 5 gear types, 5 relics, 2 enchants, den | - | - | key and text |
| `wild.yaml` | 1 line | - | - | text |
| Class passives that react to stun (section 3.1) | 13 skills | | | rework by key and text |
| Engine, UI and help (section 6) | 12 files | | | |

Freeze, shock and charm keep their words and their effect; only the safety net is new for them. `petrifying_gaze` (Cockatrice, Basilisk) stays rooted.


## 3. Skills, gear and parts that mention stun or fear but are not the source of it

Each keeps its role. "Current" is the text in `skills.yaml` / `spells.yaml` / `gear.yaml` / `config.yaml` today.

### 3.1 Skills that react to stun (the stun-reactors)

| id | owner | current | proposed rework | proposed text |
|---|---|---|---|---|
| `steadfast` | ward_knight L30 | You cannot be stunned or made to act later. | Key `steadfast` now grants immunity to `stagger` and `act_later`. Does not cover petrify (Iron Will and Oathbound do) | You cannot be staggered or made to act later. |
| `immovable` | juggernaut L1 | You cannot be stunned while you hold 3 Combo or more. | `immovable` check on `stagger` | You cannot be staggered while you hold 3 Combo or more. |
| `thick_skull` | brawler L6 | 50% chance to shrug off a stun. | key `stun_resist` becomes `stagger_resist` | 50% chance to shrug off a stagger. |
| `bulwark_of_steel` | halberdier L22 | Your Set attacks do 50% more damage and have a 25% chance to stun the enemy for 1 turn. | `set_stun` becomes `set_stagger` | Your Set attacks do 50% more damage and have a 25% chance to stagger the enemy for 1 turn. |
| `rally_point` | lord_of_the_line L10 | Each enemy you stun gives all allies +5% attack for 3 turns, up to 15%. | `rally_stun` becomes `rally_stagger` | Each enemy you stagger gives all allies +5% attack for 3 turns, up to 15%. |
| `headshot` | sharpshooter L15 | ... On a critical attack, the target is stunned for 1 turn. | effect `stagger`, gate `if_crit` unchanged | ... On a critical attack, the target is staggered for 1 turn. |
| `sentinels_bash` | sentinel L1 | ... On a critical attack, the target is stunned for 1 turn. | as Headshot | ... staggered for 1 turn. |
| `titans_crush` | titan L1 | ... If it spent 5 Combo, the target is stunned for 1 turn. | effect `stagger`, gate `if_spent` unchanged | ... If it spent 5 Combo, the target is staggered for 1 turn. |
| `earthsplitter` | warbreaker L30 | ... Each enemy hit has a 25% chance to be stunned for 1 turn. | effect `stagger`, 25% unchanged | ... a 25% chance to be staggered for 1 turn. |
| `overcharge` (passive) | lightning_mage L22 | Shocks you inflict stun 10% more often. | key `shock_stun` keeps its meaning (the shock's chance to cost the turn); only the text moves | Shocks you inflict cost the turn 10% more often. |
| `opportunist` | rogue L7 | +15% attack with skills against enemies that are bleeding, blinded or stunned. | `foe_has` `stun` becomes `stagger` and `petrify` | +15% attack with skills against enemies that are bleeding, blinded, staggered or petrified. |
| `judgement` | inquisitor L1 | +15% attack against an enemy that holds a debuff. | `foe_has` list: `stun` becomes `stagger`, add `petrify` | (unchanged) |
| `hex_luck` | warlock L22 | +8% critical damage against enemies that carry a debuff. | `foe_has` list: `stun` becomes `stagger`, add `petrify` | (unchanged) |
| `will_breaker` | dominator L10 | Foes held by stun, freeze, charm, fear, root, silence or blindness take 15% more damage. | `CONTROL` list follows (stagger, petrify in; stun out). Fear and stagger still count as held | Foes held by stagger, petrify, freeze, charm, fear, root, silence or blindness take 15% more damage. |
| `nightmare` | phantasmist L10 | Frightened foes take 15% more damage. | none | Afraid foes take 15% more damage. (wording only, matches the status name) |
| `phantasm` | illusionist L18 | The blindness and fear you inflict last 1 turn longer. | none | (unchanged) |
| `unbowed`, `unshaken` | shieldwall L22, phalanx_marshal L20 | You cannot be made afraid or made to act later. | none; `no_delay` keeps meaning "act_later" and does not stop stagger | (unchanged) |
| `lingering_curse`, `interrogate` | warlock L8, inquisitor L8 | Weaken, vulnerable, slow, blind, root, fear, silence, charm, mark, poison, bleed and burn you inflict last 1 turn longer. | none (stagger is not in `HARMFUL`, open question 4) | (unchanged) |
| `purify`, `ascension` | order_cleric L4, saint L100 | remove the same list | none | (unchanged) |
| `domination`, `shackled_mind` | dominator L1, L35 | charm longer; charmed foe you hurt may stay charmed | none | (unchanged) |
| `deep_chill`, `shatter`, `permafrost`, `glacial_edge` | ice_mage L22, L30; cryosorcerer L35, L50 | freeze passives | none. Note `permafrost` ("Freezes you inflict last 1 turn longer") now interacts with the net: see open question 1 | (unchanged) |
| `war_cry`, `song_of_courage` | warlord_of_blades L35; enchanter spell | immunity to fear | none | (unchanged) |

Gear and party immunities (spells): `oathbound` ("immunity to charm, fear and stun for 3 turns") becomes "charm, fear and stagger"; `iron_will` ("stun, freeze, shock, charm, fear, root, silence and blindness") becomes "stagger, petrify, freeze, shock, charm, fear, root, silence and blindness". Their `to:` lists change to match.

### 3.2 Gear, enchantments and parts

| id | where | current effect key / text | proposed |
|---|---|---|---|
| `maul` | gear types | `stun_on_hit: 0.1`, "10% chance to stun" | `stagger_on_hit: 0.1`, "10% chance to stagger" |
| `sling` | gear types | `stun_on_hit: 0.05`, "5% chance to stun" | `stagger_on_hit: 0.05`, "5% chance to stagger" |
| `helmet` (Great helm) | config gear | `stun_resist: 0.12`, "+12% stun resistance" | `stagger_resist`, "+12% stagger resistance" |
| `banded_mail` | gear types | `stun_resist: 0.10` | `stagger_resist`, "+10% stagger resistance" |
| `torc` | gear types | `stun_resist: 0.10` | `stagger_resist`, "+10% stagger resistance" |
| `war_scythe`, `signet_ring` | gear types | `fear_on_hit`, `fear_resist` | unchanged |
| `tollbright` (mace, Halvetia) | relics | `stun_on_hit: 0.08`, "8% chance to stun" | `stagger_on_hit`, "8% chance to stagger" |
| `lawfall` (maul, Halvetia) | relics | `stun_on_hit: 0.15`, "15% chance to stun" | `stagger_on_hit`, "15% chance to stagger" |
| `rageknot` (knuckles, Nyxara) | relics | `stun_on_hit: 0.08` | `stagger_on_hit` |
| `wrackchain` (flail, Nyxara) | relics | `stun_on_hit: 0.1` | `stagger_on_hit` |
| `wrathloop` (sling, Nyxara) | relics | `stun_on_hit: 0.15` | `stagger_on_hit` |
| `riftbrand`, `hollowreap` | relics | `fear_on_hit` | unchanged |
| Stunning (enchant) | config enchants | "Attacks that land have a chance to stun the target for a turn." `stun_on_hit: 0.1` | label **Staggering**? Keep label "Stunning" would misname the effect; proposed label Staggering, "Attacks that land have a chance to stagger the target for a turn." `stagger_on_hit: 0.1` (open question 7: the label) |
| Jarring (enchant) | config enchants | "When the wearer is struck, the attacker may be stunned for a turn." `stun_on_struck: 0.1` | "... the attacker may be staggered for a turn." `stagger_on_struck: 0.1`. Label kept |
| Terrifying, Dreadful, Beguiling | config enchants | fear / charm | unchanged |
| Mutations `storm_fist` (15% on hit), `thunder_fist` (20% on hit), `static_field` (12% when struck), `storm_crown` (20% when struck), `thunder_mane` (15% when struck) | mutations.yaml | `status: stun, turns 1` | `status: stagger`. The part text is generated by `_STATUS_CLAUSE` (monsters.py ~531): key `stun` becomes `stagger`: "stagger {who}" / "staggers {who}". `deep_freeze` is `slow`, no change |
| `wyrm` (wild) | wild.yaml | "Its roll crushes and stuns." | "Its roll crushes and staggers." |
| Den foes | config `depths.explore.den` (+ hint "they start the fight stunned") | `stun_turns: 2` | see open question 3 |


## 4. Where the same text lives (the mechanical rewrite)

Every stun and fear description exists up to four times: the ability (`abilities.yaml`), the skill copy (`skills.yaml`), the action copy (`actions.yaml`, 41 stun lines and 19 fear lines) and the monster stage skill copy (`monsters.yaml`, 24 stun lines). `spells.yaml` holds the spell versions (10 stun lines). One scripted rewrite covers all of them, with the substitutions below; a content test then asserts that no description says "stun" or "stunned" except for a petrify skill (none yet), and that every effect with `status: stagger` has "stagger" in its description and vice versa.

| From | To |
|---|---|
| `The target is stunned and loses their next turn.` | `The target is staggered for 1 turn.` |
| `Each target is stunned and loses their next turn.` | `Each target is staggered for 1 turn.` |
| `stunned for N turn(s)` | `staggered for N turn(s)` |
| `stuns its target` | `staggers its target` |
| `Stuns one enemy for 2 turns.` | `Staggers one enemy for 2 turns.` |
| `The target cowers and loses their next turn, but takes less damage while cowering.` (Terrify) | `The target is afraid for 1 turn.` |
| `afraid for 2 turns: it braces and loses its action.` (Void Maw) | `afraid for 2 turns.` |
| `frightened` (Waking Dream) | `afraid` |

"stagger" and "afraid" are defined once in the Help window (a new pair of `terms`, section 6), not in each skill: the description voice is fact lines, and the help line carries what the status does ("Staggered: acts last in the round and deals 25% less."). The numbers in that help line come from the config, as other help numbers do.

## 5. Every ability and spell that stuns, frightens, freezes, shocks or charms

Owners are the skills that point at the ability (class and level for a class skill, monster line and stage for a monster skill); "-" means no skill points at it (spell or unused). The "proposed text" column is the scripted rewrite of section 4; "(unchanged)" is a freeze, shock or charm line, which keeps its words.

Summary counts: 34 stun abilities (plus 3 stun spells), 20 fear abilities (plus 3 fear spells), 11 freeze, shock or charm abilities (plus 7 spells). Of the 34 stun abilities, 13 are owned by a class skill, 17 only by monster stage skills, and 4 by no skill (spells and unused). Of the 20 fear abilities, 2 are class-owned (Event Horizon, Waking Dream), 14 monster-only and 4 belong to no skill (spells).


### Abilities that stun

| id | owners | effect | current text | proposed text |
|---|---|---|---|---|
| `brute_shove` | armed_ape / armed_ape, burrower_brood / mound_back, worm / bully_worm, zombie / zombie | stun 1t | Hits one enemy for bludgeoning damage based on 0.8x Strength. The target is stunned and loses their next turn. Costs 2 mana. | Hits one enemy for bludgeoning damage based on 0.8x Strength. The target is staggered for 1 turn. Costs 2 mana. |
| `crushing_shove` | ant_soldier / ant_general, burrower_brood / tunneler, marrow_brood / guardian, skeleton / skeleton_lord | stun 2t | Hits one enemy for bludgeoning damage based on 1.2x Strength. The target is stunned and loses their next 2 turns. Costs 4 mana. | Hits one enemy for bludgeoning damage based on 1.2x Strength. The target is staggered for 2 turns. Costs 4 mana. |
| `shock_trap` | - | stun 1t | Hits one enemy for lightning damage based on 0.9x Intelligence. The target is stunned and loses their next turn. Costs 2 mana. | Hits one enemy for lightning damage based on 0.9x Intelligence. The target is staggered for 1 turn. Costs 2 mana. |
| `overcharge` | elemental_line / elemental_sovereign | stun 1t | Hits one enemy for lightning damage based on 1.8x Intelligence. The target is stunned and loses their next turn. Costs 5 mana. | Hits one enemy for lightning damage based on 1.8x Intelligence. The target is staggered for 1 turn. Costs 5 mana. |
| `death_roll` | serpent_line / wyrm | stun 1t | Hits one enemy for bludgeoning damage based on 1.8x Strength. The target is stunned and loses their next turn. Costs 4 mana. | Hits one enemy for bludgeoning damage based on 1.8x Strength. The target is staggered for 1 turn. Costs 4 mana. |
| `savage_leap` | cat_line / dire_cat, grasshopper / devil_hopper | stun 1t | Hits one enemy for bludgeoning damage based on 1.6x Strength. The target is stunned and loses their next turn. Costs 4 mana. | Hits one enemy for bludgeoning damage based on 1.6x Strength. The target is staggered for 1 turn. Costs 4 mana. |
| `lightning_touch` | elemental_line / spark | stun 1t | Hits one enemy for lightning damage based on 1.1x Intelligence. The target is stunned and loses their next turn. Costs 1 mana. | Hits one enemy for lightning damage based on 1.1x Intelligence. The target is staggered for 1 turn. Costs 1 mana. |
| `lightning_bolt` | elemental_line / wisp | stun 1t | Hits one enemy for lightning damage based on 1.25x Intelligence. The target is stunned and loses their next turn. Costs 2 mana. | Hits one enemy for lightning damage based on 1.25x Intelligence. The target is staggered for 1 turn. Costs 2 mana. |
| `lightning_strike` | elemental_line / storm_elemental | stun 1t | Hits one enemy for lightning damage based on 1.5x Intelligence. The target is stunned and loses their next turn. Costs 3 mana. | Hits one enemy for lightning damage based on 1.5x Intelligence. The target is staggered for 1 turn. Costs 3 mana. |
| `lightning_burst` | elemental_line / primal_elemental | stun 1t | Hits all enemies for lightning damage based on 1.8x Intelligence. Each target is stunned and loses their next turn. Costs 4 mana. | Hits all enemies for lightning damage based on 1.8x Intelligence. Each target is staggered for 1 turn. Costs 4 mana. |
| `crushing_jaws` | dark_wolf_warrior / wolf_chieftain | stun 1t | Hits one enemy for piercing damage based on 1.7x Strength. The target is stunned for 1 turn. Costs 5 mana. | Hits one enemy for piercing damage based on 1.7x Strength. The target is staggered for 1 turn. Costs 5 mana. |
| `sovereign_storm` | elemental_line / elemental_sovereign | stun 1t | Hits all enemies for lightning damage based on 1.4x Intelligence. Each target is stunned for 1 turn. Costs 14 mana. | Hits all enemies for lightning damage based on 1.4x Intelligence. Each target is staggered for 1 turn. Costs 14 mana. |
| `slugger_haymaker` | armed_ape / slugger_primate | stun 1t | Hits one enemy for bludgeoning damage based on 1.5x Strength. The target is stunned for 1 turn. Costs 4 mana. | Hits one enemy for bludgeoning damage based on 1.5x Strength. The target is staggered for 1 turn. Costs 4 mana. |
| `kong_rampage` | gorilla / great_kong | stun 1t | Hits one enemy for bludgeoning damage based on 1.8x Strength. The target is stunned for 1 turn. Costs 5 mana. | Hits one enemy for bludgeoning damage based on 1.8x Strength. The target is staggered for 1 turn. Costs 5 mana. |
| `thunder_clap` | thunder_kong / thunder_kong | stun 1t | Hits all enemies for lightning damage based on 1.2x Strength. Each target is stunned for 1 turn. Costs 12 mana. | Hits all enemies for lightning damage based on 1.2x Strength. Each target is staggered for 1 turn. Costs 12 mana. |
| `crushing_claws` | dragon / elder_dragon | stun 1t | Hits one enemy for slashing damage based on 2x Strength. The target is stunned for 1 turn. Costs 5 mana. | Hits one enemy for slashing damage based on 2x Strength. The target is staggered for 1 turn. Costs 5 mana. |
| `hunk_slam` | zombie / zombie_hunk | stun 1t | Hits one enemy for bludgeoning damage based on 1.3x Strength. The target is stunned for 1 turn. Costs 3 mana. | Hits one enemy for bludgeoning damage based on 1.3x Strength. The target is staggered for 1 turn. Costs 3 mana. |
| `rockjaw_crush` | burrower_brood / rockjaw | stun 2t | Hits one enemy for bludgeoning damage based on 1.6x Strength. The target is stunned for 2 turns. Costs 5 mana. | Hits one enemy for bludgeoning damage based on 1.6x Strength. The target is staggered for 2 turns. Costs 5 mana. |
| `pommel_break` | runeblade L15 | stun 1t | Hits one enemy for bludgeoning damage equal to 90% of your basic attack. The target is stunned and loses their next turn. Needs a light weapon or a medium weapon. Costs 4 mana. | Hits one enemy for bludgeoning damage equal to 90% of your basic attack. The target is staggered for 1 turn. Needs a light weapon or a medium weapon. Costs 4 mana. |
| `warding_bash` | ward_knight L1 | stun 1t | Hits one enemy for bludgeoning damage equal to 100% of your basic attack. The target is stunned for 1 turn. Needs a shield. Needs a medium weapon. Costs 3 mana. | Hits one enemy for bludgeoning damage equal to 100% of your basic attack. The target is staggered for 1 turn. Needs a shield. Needs a medium weapon. Costs 3 mana. |
| `sovereign_bash` | ward_sovereign L1 | stun 1t | Hits one enemy for bludgeoning damage equal to 150% of your basic attack. The target is stunned for 1 turn. Needs a shield. Needs a medium weapon. Costs 6 mana. | Hits one enemy for bludgeoning damage equal to 150% of your basic attack. The target is staggered for 1 turn. Needs a shield. Needs a medium weapon. Costs 6 mana. |
| `earthsplitter` | warbreaker L30 | stun 1t (25% chance) | Hits all enemies for bludgeoning damage equal to 120% of your basic attack. Each enemy hit has a 25% chance to be stunned for 1 turn. Needs a heavy weapon. Costs 7 mana. | Hits all enemies for bludgeoning damage equal to 120% of your basic attack. Each enemy hit has a 25% chance to be staggered for 1 turn. Needs a heavy weapon. Costs 7 mana. |
| `world_breaker` | dreadnought L100 | stun 1t | Hits one enemy for bludgeoning damage equal to 400% of your basic attack, and every other enemy for 100%. Each enemy hit is stunned for 1 turn. Needs a heavy weapon. Costs 30 mana. | Hits one enemy for bludgeoning damage equal to 400% of your basic attack, and every other enemy for 100%. Each enemy hit is staggered for 1 turn. Needs a heavy weapon. Costs 30 mana. |
| `stranglehold` | rogue L18 | stun 1t | Hits one enemy for slashing damage equal to 120% of your basic attack. The target is stunned for 1 turn. Needs a light weapon or a ranged weapon or an off-hand weapon. Costs 4 mana. | Hits one enemy for slashing damage equal to 120% of your basic attack. The target is staggered for 1 turn. Needs a light weapon or a ranged weapon or an off-hand weapon. Costs 4 mana. |
| `headshot` | sharpshooter L15 | stun 1t (on a critical attack) | Hits one enemy for piercing damage equal to 140% of your basic attack. On a critical attack, the target is stunned for 1 turn. Needs a shortbow or a longbow. Costs 4 mana. | Hits one enemy for piercing damage equal to 140% of your basic attack. On a critical attack, the target is staggered for 1 turn. Needs a shortbow or a longbow. Costs 4 mana. |
| `titans_crush` | titan L1 | stun 1t (if 5 Combo spent) | Hits one enemy for bludgeoning damage equal to 150% of your basic attack. Spends all Combo, and does 40% more for each Combo spent. If it spent 5 Combo, the target is stunned for 1 turn. Costs 5 mana. | Hits one enemy for bludgeoning damage equal to 150% of your basic attack. Spends all Combo, and does 40% more for each Combo spent. If it spent 5 Combo, the target is staggered for 1 turn. Costs 5 mana. |
| `stunning_fist` | grandmaster L35 | stun 1t | Hits one enemy for bludgeoning damage equal to 100% of your basic attack. The target is stunned for 1 turn. Costs 5 mana. | Hits one enemy for bludgeoning damage equal to 100% of your basic attack. The target is staggered for 1 turn. Costs 5 mana. |
| `sentinels_bash` | sentinel L1 | stun 1t (on a critical attack) | Hits one enemy for bludgeoning damage equal to 100% of your basic attack. On a critical attack, the target is stunned for 1 turn. Needs a shield. Costs 3 mana. | Hits one enemy for bludgeoning damage equal to 100% of your basic attack. On a critical attack, the target is staggered for 1 turn. Needs a shield. Costs 3 mana. |
| `bastion_crush` | bastion L1 | stun 1t | Hits one enemy for bludgeoning damage equal to 150% of your basic attack. The target is stunned for 1 turn. Needs a shield. Costs 5 mana. | Hits one enemy for bludgeoning damage equal to 150% of your basic attack. The target is staggered for 1 turn. Needs a shield. Costs 5 mana. |
| `shield_slam` | vanguard L15 | stun 1t | Hits one enemy for bludgeoning damage equal to 110% of your basic attack. The target is stunned for 1 turn. Needs a shield. Costs 4 mana. | Hits one enemy for bludgeoning damage equal to 110% of your basic attack. The target is staggered for 1 turn. Needs a shield. Costs 4 mana. |
| `unstoppable_advance` | lord_of_the_line L100 | stun 1t | Hits enemies at random 3 times for bludgeoning damage equal to 150% of your basic attack each time. Each attack stuns its target for 1 turn. Needs a shield. Costs 30 mana. | Hits enemies at random 3 times for bludgeoning damage equal to 150% of your basic attack each time. Each attack staggers its target for 1 turn. Needs a shield. Costs 30 mana. |
| `storm_edge_strike` | - | stun 1t | Hits one enemy for lightning damage based on 1.2x Dexterity. The target is stunned and loses their next turn. Costs 4 mana. | Hits one enemy for lightning damage based on 1.2x Dexterity. The target is staggered for 1 turn. Costs 4 mana. |
| `hold_fast` | - | stun 1t | Hits all enemies for force damage based on 0.9x Charisma. Each enemy hit is stunned for 1 turn. Costs 8 mana. | Hits all enemies for force damage based on 0.9x Charisma. Each enemy hit is staggered for 1 turn. Costs 8 mana. |
| `mind_lock` | - | stun 2t | Stuns one enemy for 2 turns. Costs 8 mana. | Staggers one enemy for 2 turns. Costs 8 mana. |

34 entries.

### Abilities that frighten

| id | owners | effect | current text | proposed text |
|---|---|---|---|---|
| `terrify` | - | fear 1t | Hits one enemy for psychic damage based on 0.6x Charisma. The target cowers and loses their next turn, but takes less damage while cowering. Costs 3 mana. | Hits one enemy for psychic damage based on 0.6x Charisma. The target is afraid for 1 turn. Costs 3 mana. |
| `sovereign_cry` | marrow_brood / brood_sovereign | fear 2t | Hits all enemies for force damage based on 0.9x Strength. Each target is afraid for 2 turns. Costs 8 mana. | (unchanged) |
| `spirit_wail` | undead_spirit / spirit | fear 1t | Hits one enemy for psychic damage based on 1.35x Wisdom. The target is afraid for 1 turn. Costs 3 mana. | (unchanged) |
| `bone_rattle` | skeleton / skeleton | fear 1t | Hits one enemy for force damage based on 0.7x Strength. The target is afraid for 1 turn. Costs 2 mana. | (unchanged) |
| `devil_screech` | grasshopper / devil_hopper | fear 1t | Hits all enemies for psychic damage based on 0.8x Dexterity. Each target is afraid for 1 turn. Costs 6 mana. | (unchanged) |
| `chicken_squawk` | evil_chicken / evil_chicken | fear 1t | Hits one enemy for psychic damage based on 0.7x Dexterity. The target is afraid for 1 turn. Costs 2 mana. | (unchanged) |
| `chimera_roar` | evil_chicken / chimera | fear 1t | Hits all enemies for force damage based on 0.7x Strength. Each target is afraid for 1 turn. Costs 6 mana. | (unchanged) |
| `sabre_roar` | cat_line / sabre_cat | fear 1t | Hits all enemies for force damage based on 0.8x Strength. Each target is afraid for 1 turn. Costs 6 mana. | (unchanged) |
| `kings_howl` | dark_wolf_warrior / wolf_king | fear 1t | Hits all enemies for force damage based on 0.9x Strength. Each target is afraid for 1 turn. Costs 10 mana. | (unchanged) |
| `moonless_night` | dark_wolf_shadow / night_paw | fear 1t | Hits all enemies for necrotic damage based on 0.9x Intelligence. Each target is afraid for 1 turn. Costs 8 mana. | (unchanged) |
| `vulture_shriek` | murder_pigeon / death_vulture | fear 2t | Hits all enemies for force damage based on 0.8x Dexterity. Each target is afraid for 2 turns. Costs 9 mana. | (unchanged) |
| `dragon_roar` | dragon / dragon | fear 2t | Hits all enemies for force damage based on 0.7x Strength. Each target is afraid for 2 turns. Costs 9 mana. | (unchanged) |
| `dread_roar` | dragon / ancient_dragon | fear 3t | Hits all enemies for force damage based on 1x Strength. Each target is afraid for 3 turns. Costs 12 mana. | (unchanged) |
| `event_horizon` | voidweaver L100 | fear 2t | Hits all enemies for void damage based on 7x Intelligence. Each enemy hit is afraid for 2 turns and loses its shield, haste, regenerate, guard and every attack, armour, ward, dodge, hit, crit, block and resist bonus. Costs 35 mana. | (unchanged) |
| `waking_dream` | phantasmist L100 | fear 2t | All enemies are frightened and blinded for 2 turns. Costs 40 mana. | All enemies are afraid and blinded for 2 turns. Costs 40 mana. |
| `cha1_wail` | chaos_host / chaos_host_f | fear 1t | Hits one enemy for psychic damage based on 1.35x Wisdom. The target is afraid for 1 turn. Costs 3 mana. | (unchanged) |
| `cha4_screech` | chaos_host / chaos_host_c | fear 1t | Hits all enemies for psychic damage based on 0.8x Dexterity. Each target is afraid for 1 turn. Costs 6 mana. | (unchanged) |
| `void_maw` | - | fear 2t | Hits all enemies for void damage based on 2.4x Intelligence. Each enemy hit is afraid for 2 turns: it braces and loses its action. Costs 15 mana. | Hits all enemies for void damage based on 2.4x Intelligence. Each enemy hit is afraid for 2 turns. Costs 15 mana. |
| `veil_of_fear` | - | fear 2t | Hits all enemies for psychic damage based on 1.1x Charisma. Each enemy hit is afraid for 2 turns. Costs 7 mana. | (unchanged) |
| `terror` | - | fear 2t | Hits one enemy for psychic damage based on 2.6x Charisma. The target is afraid for 2 turns. Costs 9 mana. | (unchanged) |

20 entries.

### Abilities that freeze, shock or charm

| id | owners | effect | current text | proposed text |
|---|---|---|---|---|
| `absolute_zero` | ice_mage L100 | freeze 1t | Hits all enemies for ice damage based on 4x Intelligence. Each enemy hit is frozen for 1 turn. Costs 25 mana. | (unchanged) |
| `eternal_winter` | cryosorcerer L100 | freeze 2t | Freezes all enemies for 2 turns. Cannot miss. Costs 30 mana. | (unchanged) |
| `prismatic_ray` | elementalist L100 | freeze 1t; shock 2t | Hits one enemy with fire, ice and lightning damage based on 6x Intelligence in all. The target burns, is frozen and is shocked. Costs 35 mana. | (unchanged) |
| `absolute_command` | dominator L100 | charm 2t | Charms every enemy below 50% of its hit points for 2 turns. Costs 40 mana. | (unchanged) |
| `sweet_offer` | - | charm 2t | Charms one enemy for 2 turns: it loses its turns, and an attack that hurts it ends the charm. Costs 4 mana. | (unchanged) |
| `freezing_grasp` | - | freeze 1t | Hits one enemy for ice damage based on 0.7x Intelligence. The target is frozen for 1 turn and loses it. Costs 7 mana. | (unchanged) |
| `static_field` | - | shock 2t | Hits all enemies for lightning damage based on 0.5x Intelligence. Each enemy hit is shocked for 2 turns: a 25% chance each turn to lose the turn. Costs 7 mana. | (unchanged) |
| `tempest` | - | shock 2t | Hits all enemies for lightning damage based on 1.8x Intelligence. Each enemy hit is shocked for 2 turns: a 25% chance each turn to lose the turn. Costs 12 mana. | (unchanged) |
| `elemental_storm` | - | shock 2t | Hits all enemies for 2x Intelligence, each with a random element of fire, ice or lightning, and gives it that element's status: burn, slow or shock. Costs 14 mana. | (unchanged) |
| `glacial_tomb` | - | freeze 1t | Hits one enemy for ice damage based on 3.2x Intelligence. The target is frozen for 1 turn. Costs 18 mana. | (unchanged) |
| `heavens_lance` | - | shock 2t | Hits one enemy for lightning damage based on 3.6x Intelligence. The target is shocked for 2 turns. Costs 18 mana. | (unchanged) |

11 entries.

### Spells that stun

| id | owners | effect | current text | proposed text |
|---|---|---|---|---|
| `storm_edge_strike` | spellblade / advanced | stun 1t | Hits one enemy for lightning damage based on 1.2x Dexterity. The target is stunned and loses their next turn. Costs 4 mana. | Hits one enemy for lightning damage based on 1.2x Dexterity. The target is staggered for 1 turn. Costs 4 mana. |
| `hold_fast` | spellbinder / advanced | stun 1t | Hits all enemies for force damage based on 0.9x Charisma. Each enemy hit is stunned for 1 turn. Costs 8 mana. | Hits all enemies for force damage based on 0.9x Charisma. Each enemy hit is staggered for 1 turn. Costs 8 mana. |
| `mind_lock` | dominator / epic | stun 2t | Stuns one enemy for 2 turns. Costs 8 mana. | Staggers one enemy for 2 turns. Costs 8 mana. |

3 entries.

### Spells that frighten

| id | owners | effect | current text | proposed text |
|---|---|---|---|---|
| `void_maw` | voidweaver / epic | fear 2t | Hits all enemies for void damage based on 2.4x Intelligence. Each enemy hit is afraid for 2 turns: it braces and loses its action. Costs 15 mana. | Hits all enemies for void damage based on 2.4x Intelligence. Each enemy hit is afraid for 2 turns. Costs 15 mana. |
| `veil_of_fear` | illusionist / advanced | fear 2t | Hits all enemies for psychic damage based on 1.1x Charisma. Each enemy hit is afraid for 2 turns. Costs 7 mana. | (unchanged) |
| `terror` | phantasmist / epic | fear 2t | Hits one enemy for psychic damage based on 2.6x Charisma. The target is afraid for 2 turns. Costs 9 mana. | (unchanged) |

3 entries.

### Spells that freeze, shock or charm

| id | owners | effect | current text | proposed text |
|---|---|---|---|---|
| `sweet_offer` | enchanter / basic | charm 2t | Charms one enemy for 2 turns: it loses its turns, and an attack that hurts it ends the charm. Costs 4 mana. | (unchanged) |
| `freezing_grasp` | ice_mage / advanced | freeze 1t | Hits one enemy for ice damage based on 0.7x Intelligence. The target is frozen for 1 turn and loses it. Costs 7 mana. | (unchanged) |
| `static_field` | lightning_mage / advanced | shock 2t | Hits all enemies for lightning damage based on 0.5x Intelligence. Each enemy hit is shocked for 2 turns: a 25% chance each turn to lose the turn. Costs 7 mana. | (unchanged) |
| `tempest` | stormcaster / epic | shock 2t | Hits all enemies for lightning damage based on 1.8x Intelligence. Each enemy hit is shocked for 2 turns: a 25% chance each turn to lose the turn. Costs 12 mana. | (unchanged) |
| `elemental_storm` | elementalist / epic | shock 2t | Hits all enemies for 2x Intelligence, each with a random element of fire, ice or lightning, and gives it that element's status: burn, slow or shock. Costs 14 mana. | (unchanged) |
| `glacial_tomb` | elemental_avatar / epic | freeze 1t | Hits one enemy for ice damage based on 3.2x Intelligence. The target is frozen for 1 turn. Costs 18 mana. | (unchanged) |
| `heavens_lance` | elemental_avatar / epic | shock 2t | Hits one enemy for lightning damage based on 3.6x Intelligence. The target is shocked for 2 turns. Costs 18 mana. | (unchanged) |

7 entries.

## 6. Code and text outside the content files

| File | Spot | Change |
|---|---|---|
| `src/worldgod/combat.py` | `STATUSES`, `CONTROL`, `DEBUFFS`, `TURN_STATUSES`; `_rank`; `_apply_status`; the turn loop (stun, fear and the three freeze, shock and charm branches); `_attack_scale` and the direct weaken scale (~1003, ~1909); damage taken (~1119, ~1593, ~1650); Set stun; `rally_stun`; `steadfast` map (~440); `immovable` (~737); the generic "is <status> for N turns" log line (~2050); the tape's action list (docstring ~1254) | as section 1 |
| `src/worldgod/content.py` | validation of effect statuses (~632 mentions Earthsplitter's stun) | accept `stagger`, `petrify`, `steady`; message text |
| `src/worldgod/enchant_keys.py` | `<status>_on_hit|_on_struck|_resist` keys | none by itself (keys come from `STATUSES`); docstring |
| `src/worldgod/codex.py` | ~157 `shock_stun`, ~178 `steadfast`, ~200 `control_exposed`, ~229 `immovable`, ~231 `stun_resist`, ~235 `set_stun`, ~243 `rally_stun` | `stun` becomes `stagger` in the keys and the phrases ("gives them a {v:.0%} chance to shrug off a stagger"; "keeps them from being staggered or made to act later"; `set_stagger`, `rally_stagger`, `stagger_resist`); `control_exposed` lists stagger, petrify and the rest |
| `src/worldgod/monsters.py` | `_STATUS_CLAUSE` (~531) | key `stagger` ("stagger {who}" / "staggers {who}") |
| `src/worldgod/designer.py` | status list (~25, ~30) | "Stagger: acts last and deals less", "Fear: can only attack or defend, and deals less", add Petrify and Steady; the default Fear example (~145) |
| `src/worldgod/explore.py` (~468), `explore_core.py` (~18) | den `foe_status` and the status adjective table (`stun: stunned`) | `stagger: staggered`, `petrify: petrified`, and the den's new `asleep` (open question 3) |
| `src/worldgod/player/screen_combat.js` | `STATUS` labels (~20), turn lines for `stunned` and `afraid` (~283, 284), intent loss (~537) | `stagger: Staggered`, `petrify: Petrified`, `steady: Steady` (good), `stunned` becomes `petrified` ("X is turned to stone and loses the turn"), `afraid` line removed (the turn is now a normal attack or defend, with the chip), intent lost for petrify, charm, freeze and shock only; the seat's action menu greys skills, spells and scrolls while Afraid |
| `src/worldgod/play_page.html` | `.tag.stun` (~44) | `.tag.stagger, .tag.petrify` |
| `content/help.yaml` | `terms` | new entries: Stagger, Afraid, Petrified, Steady (with `see:` links to Frozen, Shocked, Charmed if those exist) |
| `content/config.yaml` | `combat:` four keys (section 1.7); gear `helmet`; enchants (Stunning, Jarring); den hint text; `steadfast`-like phrase checks | as sections 1.7 and 3.2 |
| `content/gear.yaml` | `maul`, `sling`, `banded_mail`, `torc`; relics `tollbright`, `lawfall`, `rageknot`, `wrackchain`, `wrathloop` (trait text too) | as 3.2 |
| `docs/COMBAT_DESIGN.md` (~153), `docs/WRITING_ABILITIES.md`, `docs/COMBAT_FEEL.md` (~60, ~126) | status lists and the turn-action list | updated; plus an entry in `docs/CLASS_TREES_G14.md` |
| `saves.py` | a den card saved mid-explore stores `{"status": "stun"}` | a format-24 adoption maps an old `stun` to the den's new status; nothing else persists a status (fights are not saved) |

`content_staging/` carries older copies of abilities, skills, spells, monsters, mutations and config that also say stun. It is not loaded; I would leave it alone unless you say otherwise.

## 7. Tests and pins expected to move

**Determinism pins.** All four should move, because fights change outcome: age `8e239cfd...`, dungeon `02a8b19009d7e841`, wild `49c7db7f...` and LOD `25ea7505...` (wild and LOD are already off for the dark wolves and will be re-pinned by whoever lands that). The rule stays: I report the new digests and the coordinator re-pins; I do not re-pin on my own. The dungeon pin is the one most likely to hold, as F-rank fights carry few stuns; the scripted playtest is the check.

**Tests that assert the old behaviour and must be rewritten (not loosened):**

| File | Tests | What changes |
|---|---|---|
| `tests/test_g14_t8_turns.py` | `test_a_stunned_fighter_loses_both_actions` | becomes a petrified fighter; plus a new test that a staggered fighter with `act_twice` still acts twice |
| `tests/test_g14_t9_jump_set.py` | `..._a_set_that_stuns_makes_the_foe_lose_the_turn`, `..._a_stunned_holder_does_not_strike`, `..._a_stunned_foe_is_not_struck...` | Set stagger moves the foe to the back of the round; a petrified holder does not strike; a staggered one does |
| `tests/test_g14_t12_engine.py` | frozen and shocked losing turns; `..._a_shock_that_stuns_more` | freeze and shock still lose the turn; add the Steady chain cases |
| `tests/test_g14_t16_engine.py` | charm is a stop; immunities; master binding | charm still loses the turn; immunity lists use `stagger`; charm under Steady |
| `tests/test_g14_t17_engine.py` | `test_an_iron_colossus_cannot_be_made_to_act_later_but_can_be_stunned`, chance and no-chance status tests | "can be staggered"; status names |
| `tests/test_g14_t19_engine.py` | `..._cannot_be_stunned_for_immovable`, critical and spent-stack effect tests | stagger |
| `tests/test_g14_t20_engine.py` | `test_a_set_blow_does_more_and_may_stun_the_foe_it_catches`, `test_a_stun_rallies_the_party_up_to_three_times` | `set_stagger`, `rally_stagger` |
| `tests/test_enemy_intent.py` | `test_a_stunned_boss_loses_what_it_meant_to_do_and_says_something_new` | a petrified boss; plus a feared boss rewrites its intent to an attack; a staggered boss keeps it |
| `tests/test_combat_events.py`, `tests/test_enchant_effects.py`, `tests/test_equipment_types.py` | status resist, on-hit and event-shape tests | `stagger` |
| `tests/test_explore.py` | `test_a_surprise_attack_meets_stunned_foes_and_pays_extra_bio_mass` | den status (open question 3) |
| `tests/test_g14_t14/15/16/17/18/19/20/21/26_classes.py` | class tests that read skill text or effect status (about 60 lines in all) | text and key renames; the content rewrite script can rewrite the fixtures too |
| `tests/test_g14_t23_format13.py` | carried-content test | follows the save-format bump |
| `tests/test_determinism_lod.py`, `tests/test_determinism_pypy.py` | pins | new digests (coordinator re-pins) |

**New tests:** a staggered fighter acts last; a stagger landed mid-round moves the queue entry; the damage cut applies to basic attacks, skills and spells; a feared CPU fighter attacks and never uses a skill; a feared player seat is offered only attack and defend (and retreat, potion); a petrified fighter loses the turn and takes 30% less; Steady follows each of the four turn-losers and refuses the next landing; the chain cannot lose two turns in a row; two controllers in one round against one target; a multi-turn freeze runs its course then Steady; content test (section 4); help terms exist for every status a description names; the `stun` id no longer appears in content.

## 8. Build order (when Daryl approves)

1. Engine and config, with the tests above (touches `combat.py` only once the other uncommitted work on it is committed).
2. Content rewrite script (idempotent, asserts anchors, prints a diff count per file): abilities, actions, skills, spells, monsters, mutations, wild, gear, config. Run once, then the content test.
3. UI strings, help terms, designer, docs, save adoption.
4. Bars (section 9), then the pins report to the coordinator.

## 9. Bar: what chain control looks like before, and what the design does to it

Method (no source edited): I ran fights through the current engine and read the fight logs for "loses the turn" and "afraid and braces" lines. Scripts are in my scratch folder (`bar_stage.py`, `bar_before.py`, `an.py`). The "after" numbers are an estimate read off the same logs (stun and fear turns are counted as turns taken; a freeze, shock or charm straight after a lost turn is counted as blocked by Steady). They are not a re-simulation: the fights would not play out identically, and the damage cuts and the fear restriction are not priced in. The real "after" bar belongs to the build.

**A. Computer parties in the world, 30 days, two seeds (`starter`, `alt`).** 180 fights. Two fights had any lost turn (both fear, 3 turns in all); no stun, freeze, shock or charm turn was lost at all. Natural dungeon and hunt fights rarely involve control today, which matches your "it doesn't happen often".

**B. Targeted: a party of four (random adventurer classes, gear on, level of the stage) against one creature of each of the 36 monster stages that carry a stun, fear, freeze, shock or charm skill, 12 fights each (432 fights).**

| | Before (current engine) | After (estimate) |
|---|---|---|
| Fights in which someone lost a turn | 88 of 432 (20%) | 4 (1%), all a charmed foe |
| Turns lost | 334: 283 fear, 47 stun (all of them on the party), 4 charm (on foes, from the party's own Sweet Offer) | 4 (the charms) |
| Fights with a fighter losing two turns running | 35 (8.1%) | 0 |
| Fights with three in a row | 1 | 0 |
| Party members who lost a turn and never acted in that fight | 57 (of 330 party turns lost) | 0 |
| Party wins | 427 of 432 | not re-simulated |

Where it bites today: Chaos host C (Screech, all-enemy fear): 77 lost turns in 12 fights, 12 of 12 fights with a chain; Death Vulture (Shriek, 2 turns of fear for all): 60 lost, 10 chains; Dire Cat (Savage Leap, Sabre Roar): 47 lost, 7 chains; Devil Hopper (Devil Screech): 43 lost, 5 chains, 13 fighters never acted; Sabre Cat: 39 lost; Night Paw (Moonless Night): 23 lost, 9 never acted. The pattern is clear: **fear, not stun, is the chain-lock today** (283 of 334 turns), because the all-enemy fear skills take the whole party's turns at once. So the fear rework, more than the stun rework, is what ends "I lost without taking a turn". This bar has no freeze or shock at all (no monster has one; they are player spells), so the Steady rule is untested by it; the build's engine tests cover it (section 7).

**What the bar cannot tell yet:** how strong a feared or staggered fighter is (15% and 25% are unchecked), whether bosses that lean on stun and fear (Thunder Kong, Death Vulture, Chaos host) get too easy once their control is a damage cut, and how the new bird and serpent stages land. Those come from the after-bar with the numbers in 1.7, on the same scripts, before any pin is re-taken.

## 10. Open questions for Daryl (each with my recommendation)

1. **Multi-turn turn-losers.** Eternal Winter freezes for 2 turns and Sweet Offer charms for 2 turns. If Steady is granted the first time the turn is lost, the second turn is cancelled and a 2-turn freeze equals a 1-turn freeze (and Permafrost's "+1 turn" does nothing). Recommendation: a multi-turn hold runs its course (the caster paid for it), and Steady starts when the last held turn-loser ends. The net then stops chains built from separate landings, which is the problem you described, and leaves the 100-level capstones intact.
2. **Fear's menu.** You said attack or defend. Retreat and potion are not skills: recommendation is that they stay available, so fear cannot stop a retreat or a heal. Fear's damage cut: 15% (above), because the lost skills are the main cost.
3. **Den sleepers.** Sleeping foes start the fight "stunned for 2 turns" (the surprise attack). Stagger would not make them sleep. Recommendation: a small `asleep` status that loses the turn like the old stun, 2 turns, not covered by the net (it is the reward for the surprise attack), no damage cut, shown as "Asleep". Text "they start the fight asleep".
4. **Stagger in the cleanse lists.** Purify, Ascension, Lingering Curse and Interrogate list weaken, vulnerable, slow, blind, root, fear, silence, charm, mark, poison, bleed and burn. Recommendation: leave stagger out (it is short and mild; the lists stay the same length).
5. **Internal name.** Rename the id `stun` to `stagger` everywhere (about 170 content lines and about 170 test lines), or keep `stun` as the internal id and only change the words. Recommendation: rename; an id that names a different mechanic than its label is a trap, and the rewrite is mechanical.
6. **Petrify coverage.** Steadfast and Immovable cover stagger only; Iron Will covers petrify; Oathbound keeps its three (charm, fear, stagger). Recommendation: as written; the bird and serpent stages then have an answer in Iron Will and gear (a `petrify_resist` key comes free with the new status) and not in a passive.
7. **Enchant label.** "Stunning" would name a mechanic that no longer exists. Recommendation: rename to "Staggering" (the id changes with it; the build checks how rolled loot stores its enchant before renaming).
8. **Stagger on bosses.** A boss acts once; staggered it acts last and 25% lighter, which is a smaller effect than the stun it replaces. That is the point of the rework; the Rally Point and Titan's Crush reward loops keep working. Nothing to decide, listed so the numbers in section 9 are read with it in mind.

## 11. Built (T53)

Built to the section-10 recommendations. Where it differs from the plan or decides something the plan left open:

- **Numbers** (`config.yaml`, `combat`): `stagger_damage` 0.25, `fear_damage` 0.15, `petrify_taken` 0.30, `steady_turns` 1. Each is one key; `stagger` acts last by sorting into the `act_last` tier.
- **Stagger landed mid-round** moves the holder's place in the queue to the back (`defer`); it is ticked once per round (`begun`), so a deferred turn does not count down twice.
- **Fear** keeps the turn. Player seat: skills, spells and scrolls show `usable` false with "Afraid: you can only attack or defend.". CPU fighters attack (the intended foe if valid, else the weakest), or brace below `defend_below`. Retreat and potions stay.
- **Petrify** loses the turn and takes `petrify_taken` less damage. The Basilisk's Stoning Gaze (single target) and the Medusa's (`targets: N`, and the full-board one) are T54 content; the engine is ready for both.
- **Steady** is granted when the turn is lost, and recorded on that turn's event so the page shows the chip at once. A hold of two turns runs its course first. A shock loss grants it at once (shock is a chance, not a hold) and the shock roll is skipped while steady. Log line: "X steadies."
- **`asleep`** is a new turn-loser outside the net, for the dens' sleepers: `depths.explore.den.sleep_turns` (was `stun_turns`). A den saved before the rework holding `{"status": "stun"}` loads as asleep (`explore_core.put_status`).
- **`targets: N`** on an `all_enemies` ability hits N different foes drawn at random from those standing (fewer if fewer stand). `validate_content` accepts it on `target: all_enemies` only, an integer of 1 or more. `pick_ability` counts at most N hits.
- **Names kept:** enchant id `stunning` (saved wishes) with the label "Staggering"; the skill id `stunning_fist` with the label "Staggering Fist"; the `shock_stun` key (its text says "cost the turn"). Renamed: `stun_resist`, `stun_on_hit`, `stun_on_struck`, `set_stun`, `rally_stun` to their `stagger` forms.
- **Unchanged on purpose:** `no_delay` (Unbowed, Unshaken) still blocks only act_later; Steadfast and Immovable cover stagger only; stagger is not in the cleanse lists. Log lines for other statuses ("X is silence for 2 turns.") keep their old wording; only stagger, petrify and fear read as "X is staggered for 1 turn.".
- **Help and codex:** terms `stagger`, `afraid`, `petrified`, `steady` in `content/help.yaml` (the percentages are read from config); the codex phrases for the renamed keys.
- **Tests:** `tests/test_control_rework.py` (22), and the stun fixtures across the engine and class tests moved to stagger, petrify, asleep.

### Bar, after (same 432 fights: 36 control-carrying monster stages x 12, a party of four each)

| | Before | After |
|---|---|---|
| Fights with a lost turn | 88 (20%) | 4 (1%; all charm) |
| Turns lost | 334 (283 fear, 47 stun, 4 charm) | 4 (charm) |
| A fighter losing two turns running | 35 fights | 0 |
| Party members who never acted | 57 | 0 |
| Party wins | 427/432 | 427/432 |
| Afraid turns (now played, attack or defend only) | n/a | 284 |
| Staggers landed | n/a | 75 |

Danger is unchanged (same win count); what went is the lost turn.

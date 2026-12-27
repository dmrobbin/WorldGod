# G13 and G14: skill rules and the class tree rework (build plan)

Status: **approved by Daryl 2026-12-26 with every recommendation (D1 to D7, D4 as proposed in section 5). Built: T0 to T12 (T5 in two parts, T5b; T6 to T8 are committed as 7229c9c and T9 to T11 as 5aab8ce; T12, the Arcanist and the three mages, is built and awaits its snapshot). Next: T13.** Written 2026-12-26 by Thane. It follows `docs/GAME_PLAN.md` (rows G13 and G14),
`docs/CLASS_TREES.md` (the design: every combat tree and the "Session 4 review decisions" are approved), `docs/IDEAS_PLAN.md`
section 3 (the skill model) and the shape of `docs/EQUIPMENT_G11.md`. `docs/CLASS_REDESIGN_GOAL.md` is superseded for the combat
trees and only matters for the non-combat castes, which are G18 and out of scope here.

Counts marked "measured" come from loading `content/` as it stands in the working tree (read only) and reading `skills.py`,
`skilltree.py`, `progression.py`, `spells.py`, `combat.py`, `class_choice.py` and `saves.py`. Section 8 says what I did not check.

## 1. Summary

G13 and G14 are one project in two layers.

- **G13 (the rule):** a skill belongs to a *tree* (the basic class at its root) or is *core*. Core skills are marked skill by skill
  in the design (the stars in CLASS_TREES). Leave a tree and its class skills stay in your book, greyed out with the reason, and
  their passives stop. Come back and everything is as you left it, upgrades included. Today the opposite happens: a class change
  **deletes** every non-core skill (`skills.forget_specialties`). G13 is small (about three steps) and ships first, on today's content.
- **G14 (the content):** about **37 new combat classes** (11 arcane, 20 martial counting Phalanx's two, 6 faith), three renames
  (Conjurer to Arcanist, Swordsman to Fighter) and one merge (Skirmisher and Duelist into Rogue), and roughly **500 new skills and
  spells** (about 293 martial and faith skills and about 200 arcane passives and weapon skills plus about 150 spells and buffs, from
  my count of CLASS_TREES; spells.yaml has 62 today). Combat classes go from 30 to about 66.

What I found that shapes the plan:

- **The content is mostly not the hard part; ten pieces of engine are.** Today the fight has no stat-buff statuses at all (the only
  buffs in use are shield, haste, taunt, guard and regenerate), no stacks, no hidden, no jump, no "set" reaction, no guard of a single
  ally, no "can't fall below 1 HP", no act-twice, no mid-fight resurrection. Most of the approved trees lean on at least one. The
  engine steps go **first and with stub content**, exactly as G11 did, so each can be tested alone.
- **G11 already built the hard half of the weapon side.** Rows and Reach, counters (`counter` status with `on`, `uses`, `crit`),
  Block, `strike()` already knowing `source` (blow, skill, spell) and `delivery`, and ability-level `lifesteal` all exist. Scoped
  buffs only need to read the `source` that is already there.
- **Name collisions are real.** A scripted scan of CLASS_TREES finds about a dozen skill or spell names used twice (list in 5). The
  one-name rule is enforced by `test_k1_move_names`, but that file has **no global label-uniqueness test over class skills and
  spells**, so the first job of the build is to write one and have it fail on the draft.
- **Most of the world is Swordsman.** At day 0 a fresh world has about 50 swordsmen, 45 pikemen, 40 sentinels, 33 brawlers and 7 to 10
  conjurers (seed demo), and `world.yaml` names about 40 swordsman people. The rename is therefore wide (71 test files, 199 lines
  name `swordsman`) but mechanical, and CPUs take the new classes through `class_choice.py` without code, as it is data-driven.
- **Old saves need a real migration** (format 13): classes, histories, skills, known spells, picks and the carried content table all
  change. Daryl's two caster saves (Superbian and Gandalf, both Conjurers, format 7) are the ones it must carry.

Recommendation in one line: **G13 first on today's content; then the class ids are renamed once, mechanically; then the engine in
small, separately testable steps with no content using it; then the trees in nine reviewable groups, arcane first; the save
migration and the CPU bar come after the classes exist; Phalanx last and on its own.**

## 2. Current state (measured)

### 2.1 What is there today

| Thing | Today |
|---|---|
| Combat classes | 30 with caste `combat` (12 arcane, 18 martial). 10 basic, 13 advanced, 7 epic. The other 45 classes (labour 13, noble faith 11, social 11, succession 7, brood/queen 3) are out of scope |
| Skills | 1020 in `skills.yaml`: 622 class skills, 317 monster skills (`monster:` field), 85 with a `family` (the family spines), 55 with `role: core`. 47 carry `core_passive: true` (a codex display flag only). 42 have `upgrade_of`. Each combat class holds 6 to 12 skills; most basics have 9 with 1 or 2 actives; epic skills sit at class levels 44 to 68 |
| Abilities | 310: 237 damage, 37 buff, 16 heal, 12 debuff, 6 summon, 2 cleanse. An active class skill needs an existing `action` in `actions.yaml` (validated; 249 skills have one) and an `ability` key that exists |
| Spells | 62 in `spells.yaml`: conjurer 5, spellblade 7, archmage 5, warlock 6, voidweaver 4, ward_knight 4, ward_sovereign 4, illusionist 4, spellbinder 5, runesmith 5, enchanter 4, warder 9. The Conjurer's five: spark_dart, flame_bolt, ice_shard, mage_ward, mend_touch (`mend_touch` is used only in spells.yaml) |
| Spell book | A skill with `spell_picks`; a pick chooses from the class's `spell_lines`; tier by `config.spells.tier_level`; `has_spell_book` accepts any class's book skill (D6 of G11). 12 spell book and spell focus skills exist and are `role: core` |
| Statuses | stun, bleed, burn, poison, slow, haste, weaken, vulnerable, shield, regenerate, fear, charm, silence, blind, taunt, mark, guard, root; `counter` handled with `on`/`uses`/`crit` |
| Passive effect keys | attack, strength, defence, crit_chance, crit_damage, dodge, ward, block, lifesteal, `<type>_bonus`, `<status>_on_hit` / `_on_struck` / `_when_struck` / `_resist`, `<type>_resist` |
| Prerequisites | an advanced class needs exactly one basic prerequisite; an epic exactly one advanced (validated). A `hybrid` tier is validated and unused |
| Class change | `progression.change_class` (line 336) calls `skills.forget_specialties`; the class level resets to `progression.reset_level` (1); `class_history` and `reached_level` give prerequisites; `max_level` 100 |

### 2.2 Where each old combat class goes

"Keep" means the id stays and its skills and spells are rewritten to the new tree; "rename" means a new id and a migration row.

| Old class | New home | Notes |
|---|---|---|
| conjurer | **rename to Arcanist** | Keeps spark_dart, flame_bolt, ice_shard, mage_ward. **Mend Touch leaves** (healing is the Cleric's); the CPU conjurer loses its self-heal |
| spellblade (conjurer 7) | keep, now from Arcanist 10 | Gains the Runeblade epic above it |
| archmage (spellblade 25) | keep id, **prerequisite changes** to "any element mage at 25" | Meteor Shower moves to the Pyromancer. Old holders keep the class |
| warlock (conjurer 8), voidweaver | keep, warlock now from Arcanist 10 | |
| (new) fire / ice / lightning mage, pyromancer, cryosorcerer, stormcaster, elementalist | new, off the Arcanist | Elementalist needs all three mages (3-of-3 prerequisite) |
| warder | keep (basic) | Loses healing to the Cleric; which of its 9 spells are heals I have not audited |
| runesmith, ward_knight (warder 7) | keep, now from Warder 10 | New epic Rune Master above Runesmith |
| ward_sovereign | keep | |
| enchanter | keep (basic) | |
| illusionist, spellbinder (enchanter 7) | keep, now from Enchanter 10 | New epics Phantasmist, Dominator |
| swordsman | **rename to Fighter** | Advanced by weapon weight: Blade Dancer (new), Blademaster, Warbreaker (new); epics Sword Saint (new), Warlord of Blades, Dreadnought (new) |
| blademaster (swordsman 8), warlord_of_blades | keep, now from Fighter 10 | |
| skirmisher, duelist | **merge into Rogue** (new id) | Shadowstalker and Shadow Lord stay under it; fencing_master stays; new Blade Virtuoso, Ranger, Deadeye and the rest per the Rogue tree |
| fencing_master (duelist 10), shadowstalker (skirmisher 8) | keep, now from Rogue 10 | |
| brawler, juggernaut, titan | keep | New branch Martial Artist, Grandmaster |
| pikeman, halberdier | keep | New Dragoon; Phalanx Spear and Marshal last |
| reaver, marauder | keep | New Ravager |
| sentinel, shieldwall, bastion | keep | New Vanguard, Lord of the Line |
| (new) archer, sharpshooter, marksman, warbow, arrowstorm | new | Bows only, back row |
| (new) order cleric, high priest, saint, chaos cleric, inquisitor, grand inquisitor | new, combat caste, faith | The old priest basics stay non-combat for G18 |

So: 30 combat classes become about 66; nothing is lost except `conjurer`, `swordsman`, `skirmisher` and `duelist` as ids.

### 2.3 Who holds the old classes

- **Fresh worlds at day 0** (seed demo; alpha and beta not counted): swordsman 50 to 56, pikeman 44 to 47, sentinel 40, brawler 33,
  shieldwall 15, blademaster 15, halberdier 14, conjurer 7 to 10, juggernaut 7, warlord_of_blades 5, bastion 3, and one each of
  marauder, fencing_master, titan, shadow_lord, archmage, spellblade. **No skirmisher or duelist at day 0.** `world.yaml` names about
  40 swordsman people and no conjurer.
- **Daryl's saves** (sidecars read only): auto-1 Superbian, conjurer, format 7; slot-3 Gandalf, conjurer, format 7; slot-1 and auto-2
  George, monster "Kongling", format 11; slot-2 Norton, monster "Murder Pigeon", format 11. `level-up-pending.save` and
  `p1-character.save` were not inspected.
- **After 100 days** the class mix has not been measured yet (see 8); T0 measures it on three seeds. `tests/balance/class_report.py` is the tool; the existing balance JSONs carry no per-class mix.

### 2.4 Where the old ids are named in the code

- Tests: `swordsman` 71 files and 199 lines; `conjurer` 28 files and 89 lines; `duelist` 10 files and 15 lines; `skirmisher` 4 files and 11 lines.
- Source and content: `swordsman` in `creation.py:9`, `designer.py:73`, `explore.py:572`, `model.py:235`, `roster.py:23`
  (`DEFAULT_CLASS`), `screen_start.js:10`, `playerview.py:126`, `config.yaml` (968 `start_class`, 991, 1373, 1403), `world.yaml`; `conjurer` in
  `progression.py:284` (a comment) and `config.yaml:1374`; `skirmisher` only in `actions.yaml` labels. One test pins ten starting classes
  (`test_g8_engine.py:269`, `len(options["classes"]) == 10`).
- Balance tools `g11_baseline.py` and `g12_baseline.py` (`PARTY` names swordsman, pikeman, conjurer, warder) and a few others.

## 3. The G13 rule

### 3.1 The model

- A skill's **tree** is the basic class at the root of its class's first prerequisite chain (`class_root`, which exists). The Arcanist
  tree therefore includes the three mages, Spellblade, Runeblade, Warlock, Voidweaver, Archmage and the elementals (D2 below).
- A skill is **core** when it is marked so. The marking is per skill; it replaces the present `role: core` for class skills (the
  family spines and the spell-book skills keep it; D1). Core skills work in every tree.
- A **class skill** works only while the person's current class is in its tree. Monster skills (the `monster:` field) are exempt.
- Away from its tree, a class skill: stays in `person.skills`; shows in the skill book **greyed with the reason** ("Needs the Fighter
  line"); its passive does not apply (`_active_now`); its action is locked in the fight menu with the same reason (`combatant_of_person`);
  it does not count toward anything that reads active skills.
- Returning to the tree wakes it. Upgrades stay because `person.skills` is kept (`upgrade_of` is read from it).

### 3.2 What changes in code

| Place | Change |
|---|---|
| `skills.forget_specialties` | Stops forgetting. Called from `progression.change_class` (336); either removed or kept as a function that returns an empty list so callers and tests keep working |
| `skills.usable_now` (209) | Gains the tree check beside `gear` and `requires_weapon`; one reason string for the three, so every screen that already shows a locked reason shows this one |
| `skilltree.annotate` | A "greyed: other line" state, with the tree's name |
| `spells.castable`, `has_spell_book` | A spell of another tree is not castable unless a Spell book skill is held, which is core (D1), so the rule is "spell needs a book" and nothing else changes; any class's book still lets you cast |
| `skills.learn` | New skills are learned in the current class's pool only, as today; a re-entered tree does not re-learn, it wakes |
| codex / class card / skill book pages | Show the grey state and the reason; a "leaving this class greys out N skills" line on the class-change confirmation |

### 3.3 What G13 does not do

It does not mark any skill core in the new trees (that is G14 content: the stars). On today's content it marks the 55 `role: core` skills core and everything else class, so the
visible change in G13 alone is "the skills I had are still there, greyed".

## 4. Engine pieces (checked against the code)

"Exists" means I found it in the code or in G11's work; "New" means it must be built. Every New item is built with stub content in a
test first, and nothing uses it until a tree does.

| # | Piece | Used by (CLASS_TREES) | Status | How |
|---|---|---|---|---|
| E1 | Scoped buffs (spells only, skills only) | every "+N% skill attack" and "+N% spell damage" | **New** (a small one) | `strike` already receives `source`; passive keys get an `applies_to` list (`blow`, `skill`, `spell`) and `delivery`. Flat today for crit, dodge, hit; they become read-through functions |
| E2 | Stat-buff statuses | Warlord's Presence, Flowing Steel, every "party +N%" | **New** (the largest engine item) | Statuses `attack_up`, `crit_up`, `dodge_up`, `hit_up`, `armour_up`, `ward_up`, `block_up` (and the debuff mirrors) with amount and turns, read in `strike`, shown in the fight tape. Today only shield, haste, taunt, guard and regenerate act as buffs |
| E3 | Stacks | Combo, Bloodlust, Devotion, Momentum, Storm Surge, Rising Heat, Saturation | **New** | One counter per fighter, `stacks: {name: n}`, with max, gain on hit or kill or heal, spend by finishers, decay at fight end; shown on the fighter card |
| E4 | Hidden | Shadow Lord's Veil, Unseen, stealth openers | **New** | A status: not targetable by single-target blows until it acts; breaks on its attack; first strike bonus read by `strike` |
| E5 | Jump | Dragoon | **New** | A fighter is untargetable 1 or 2 turns, then lands and strikes; "can't be countered" is a flag on the landing blow |
| E6 | Set (stance) | Set for Charge, Hedge of Spears, Thousand Spears | **New** | A reaction before a foe acts: the first (or every) foe that acts this turn takes the Set blow; needs an initiative-aware hook in the turn loop |
| E7 | Guard one ally, Cover, Aegis, redirect all | Guard Ally, Cover, Aegis, Lord of the Line | **Part** | `guard` exists (redirects every blow aimed at allies, for N turns). New: a per-ally target, a cover chance, and a "block protects the ally beside" trigger |
| E8 | Can't fall below 1 HP (N turns) | Last Stand, Stone Body | **New** | A clamp in the damage step with turns; clears at fight end |
| E9 | Act twice; act first, sooner, later, last | Sword Saint, Frenzy, Ram, Driving Thrust | **New** | Initiative modifiers and an extra action per turn; the turn order is rebuilt each round, which it already is for speed |
| E10 | Mid-fight resurrection | Saint, Phoenix | **New** | `fallen` is appended at hp <= 0 today. Resurrection removes the fighter from `fallen`, restores hp and clears statuses; a fall counts only when the fight ends (Daryl, 2026-12-26), so the permadeath screen sees the end-of-fight list |
| E11 | Lifesteal as a skill effect | Reaver, Brawler, Ravager | **Part** | Ability-level `lifesteal` is applied in `strike(..., lifesteal=spec.get("lifesteal"))` and unused in content; it is **not in the content validator**. Add the validation; the passive "skills heal for X% of damage" is lifesteal scoped by E1 |
| E12 | Block, Reach, counters | Sentinel, Pikeman, Rogue | **Exists** (G11) | The Receive the Charge, Riposte and parry skills use the existing `counter` status and the `block` key |
| E13 | Knocked down | Hold Fast, Thick Skull | **New wording** | The engine has no "knocked down". Map it to stun resist plus "can't be made to act later" (E9). I would reword the two descriptions rather than add a status (D5) |
| E14 | Any-of and all-of prerequisites | Archmage (any element mage 25), Elementalist (all three mages) | **New** | Validation forbids both today (an advanced class has exactly one basic prerequisite). Add `prerequisites_any` and `prerequisites_all`; `class_choice.py` and `reclass.py` read prerequisites and must be taught both |
| E15 | "% of a basic blow" damage basis | "Spear Wall Thrust 140%", "Ruin 250%" | **New** (small) | Today `ability_power = stat x scale x might + weapon_bonus`. Add `power: share` meaning `c.attack x share`, so a skill reads the same as its description. A fork: D3 |
| E16 | Per-skill mana costs, spell levels, training cost | every new class | **Content, not engine** | The design does not give numbers. They are set at the first balance pass (section 7, steps T14 to T15). Today's `training_cost` for a class is of order 40 for blademaster, `default_cost` 20 |
| E17 | Class-level 100 | every epic's signature skill | **Not verified** | `max_level` is 100 in config; whether a class reaches 100 in play was not measured |

Two things already work that the trees need and I checked: `taunt` and `shield` and `root` as they are; `haste` and `slow` use the flat
config shares. Slow (20%) in the mutation texts is the same status.

## 5. The name check

"One name per skill" is enforced by `test_k1_move_names` (it checks that no class skill shares an ability with another skill, per-fighter
view labels and monster paths). **It has no global label-uniqueness test over class skills and spells**, so a duplicate such as a spell
and a skill both called "Binding Word" would pass today.

- **New test (first thing, T1):** every label across class skills, spells and abilities is unique, except a short list of declared
  exceptions in config. The one approved exception is **Smite**, on the Order Cleric and the Chaos Cleric: two skills with their own
  effects and moves that share a label (Daryl, 2026-12-26). The test names the pair and fails if the pair becomes a third.
- **Duplicates the design contains today** (from a scripted scan of CLASS_TREES; the Session 4 renames are already applied):

| Name | Where it is used twice | Proposed (Lindverne): the second one is renamed |
|---|---|---|
| Binding Word | Spellbinder passive and spell | the passive becomes **Tightened Bonds** |
| Hold Fast | Spellbinder spell and Phalanx Marshal passive | the passive becomes **Stand Firm** |
| Ice Armour | Ice Mage defensive spell and party buff | the party buff becomes **Winter's Mantle** |
| Judgement | Ward Sovereign (35) and Inquisitor (1) | the Ward Sovereign's becomes **Retribution** |
| Lunge | Spellblade and Fencing Master | the Spellblade's becomes **Flash Lunge** |
| Rend | Spellblade spell and Reaver skill | the spell becomes **Rending Edge** |
| Rune Ward | Runeblade passive and Warder spell | the passive becomes **Rune Guard** (Daryl, 2026-12-26: the Warder passive `rune_ward` is **Glyph Ward** and the Runeblade's level-20 passive keeps "Rune Guard") |
| Shield Rush | Ward Knight and Sentinel | the Ward Knight's becomes **Warding Charge** |
| Sovereign Ward | Ward Sovereign passive and spell | the passive becomes **Sovereign Bulwark** |
| Void Veil | Voidweaver passive and spell | the passive becomes **Void Step** |
| False Path | Illusionist passive and spell | the passive becomes **Misdirection** |
| Unseen | Illusionist and Shadowstalker | the Illusionist's becomes **Unnoticed** |

  Existing content also has near-duplicates (Hit And Run / Hit and Run, Blade And Spell, Warden's Oath twice, Phantasm, Riposte, Feint)
  that the same test will list. Names for the draft are proposed above (D4). The near-duplicates in existing content follow the same rule in T1: the older id keeps the name, the newer is renamed, and the list goes to Daryl with T1's report.

## 6. CPUs

- `class_choice.py` is data-driven: it reads caste, tier, prerequisites and grades, weights safe against martial by caste (`taste`),
  and names classes only in the `need` rules in config. New classes join automatically; the rename must also edit the `need` rules and
  `config.yaml` lines 991, 1373, 1403 (the lines that name swordsman) and 1374 (conjurer).
- `skills.pick_ability` scores `ability_power x targets`, heals when an ally is below `heal_below`, skips buffs already held. It has
  no logic for stacks, stances, Jump or finishers: a CPU would use them as plain attacks, or not at all if the skill's `power` is zero.
  For G14 the CPU only needs **not to waste or break** the new skills (a rule that skips a skill that needs a missing stack), not to play them well.
- `spells.spend_picks` picks spells by kind share (damage 2 : heal 1 : buff 1 : debuff 1 : cleanse 0.5). With Mend Touch gone from the Arcanist and
  healing moved to the Clerics, **no CPU caster heals until Clerics exist in numbers.** Check it in the bar run.
- Two CPU consequences to measure rather than guess: (1) swordsmen and pikemen dominate day 0, so the Fighter and Pikeman trees carry
  the economy's fights; (2) new classes the CPUs prefer by `taste` could change who dies and how fast the population grows.
- **The bar, as for G10 and G11:** a 100-day run on 3 seeds (demo, alpha, beta) with the same tolerances as the G11 bar. Record the class
  mix at days 0, 50 and 100, deaths by class, population, famine events, realm score and the brood numbers. The brood numbers are in
  the bar because brood behaviour is on hold: nothing here may change it.

## 7. Old saves (format 13)

A save carries its own content (`world.content`), so an old save keeps working on the content it was written with, and the
migration's job is to move it forward **only when asked** (`saves.py`: `MIGRATIONS` keys 1 to 11, `@_step(n)`; `FORMAT_VERSION` is 12).

Precedent: the frost to ice step rewrote every string with a whole-string map, and Daryl chose to rename everything. The G14 step does
the same for classes and skills:

1. Rewrite `person.cls`, `class_history`, `class_log` and `legacy` through the class map (`conjurer` to `arcanist`, `swordsman` to
   `fighter`, `skirmisher` and `duelist` to `rogue`).
2. **History merge for Rogue:** a person who held both skirmisher and duelist keeps the higher level of each as the Rogue's, so a
   prerequisite they met stays met.
3. `skills`, `skill_levels`, `active_skills`: rewrite where an id was renamed; **drop an id that no longer exists**; keep the rest.
4. `known_spells`, `focus`, `pending_picks`: rewrite; a removed spell (`mend_touch`) is **refunded as a pick**, so nothing is lost.
5. Swap in the current `classes`, `skills`, `abilities`, `spells` and `actions` tables in the carried content, then run `learn()` so a
   person gets the skills their level now qualifies for. Config keys the new engine needs are added.
6. **Archmage holders** keep the class (the prerequisite change does not remove an existing class).
7. If the call gives no current content (an old tool loading a world), the world stays on its own consistent old content and is not migrated. The marker for "migrated" is recorded so a later load can try again.

Tests: a conjurer fixture at format 7 loads to an Arcanist with its spells; a person with a removed skill loses it and is not left
with a dangling id; a person with both skirmisher and duelist history becomes a Rogue with the higher; an old fingerprint and a new
one are told apart; a fight from a migrated person gives the same numbers as the unmigrated one on content that did not change.

## 8. Build order

Digests: age `8593e12ab44f1e02`, dungeon `ad61e7077c8094fc`, wild `49c7db7fee60c912`, LOD `904d5f8eb739744b`. A step that adds classes
or actions to the content, or renames an id that appears in a sort, **moves the digests** and re-pins with a dated reason ("was ...").

| Task | What | Tests | Moves digests |
|---|---|---|---|
| **T0 Baseline and instruments** | `before_g14.json`: a snapshot of every old combat class (skills, spells, the combatant's numbers at levels 10, 30, 60); the 100-day class mix and deaths on 3 seeds; the name-collision report; the digests | Harness smoke; the JSON stable for a fixed seed | No |
| **T1 The name test** | The global label-uniqueness test over class skills, spells and abilities, with the Smite pair declared; it **fails on today's content for the near-duplicates** and passes once they are renamed (a small content edit) | The test names each collision; an exception outside the list fails | No |
| **G13** | | | |
| **T2 Tree and core model** | `skill_tree(content, sid)`, `is_core`, `class_root` use; the core marking per skill; validation | Every class skill has a tree; every core skill is marked; monster skills are exempt | No |
| **T3 Greying and passives stop** | The tree check in `usable_now`; passives off in `_active_now`; the combat menu locks with the reason; the skill book, class card and codex show the grey state | A Fighter who becomes a Rogue keeps the skill, it is greyed with the reason, its passive does not apply, its action is locked; a return wakes it; the class change confirmation lists the count | Only if a CPU changes class in 100 days (then re-pin) |
| **T4 Keep on change** | `forget_specialties` stops forgetting; upgrades survive; the migration of old state is not needed (nothing was kept before) | A class change keeps `person.skills` and `skill_levels`; a re-entered tree has every upgrade | Possibly (CPU class changes) |
| **Rename** | | | |
| **T5 Class ids, one mechanical step** | `conjurer` to `arcanist`, `swordsman` to `fighter`, `skirmisher` and `duelist` to `rogue` (merged, so a basic class is removed); `content`, `world.yaml`, `config.yaml` rules, `roster.DEFAULT_CLASS`, `creation.py`, `designer.py`, `explore.py`, `model.py`, `playerview.py`, `screen_start.js`, tests (about 100 files), the balance tools. A **temporary alias table** lets an old id resolve while the migration is built | The suite passes with only the ids changed; every combatant snapshot equals T0 apart from the id | **Possibly** (sorted order by id); re-pin if so |
| **Engine, stub content only** | | | |
| **T6 Scoped buffs and stat-buff statuses (E1, E2)** | The `applies_to` read-through, the seven buff statuses and their mirrors, the tape lines | Each key tested against a stub fight; a "spells only" buff does not touch a blow | No |
| **T7 Stacks (E3)** | The counter, gain, spend, decay, max, display | Gain on a hit and on a kill; a finisher spends; decay at fight end; no draw of a die when none is held | No |
| **T8 Hidden, guard variants, can't-fall, initiative and act-twice (E4, E7, E8, E9)** | One group because they share the turn loop | Each alone; a hidden unit is not a legal target until it acts; "act last" and "act twice" under haste; two fighters with Can't-fall finish a fight in under 30 rounds | No |
| **T9 Jump and Set (E5, E6)** | The two turn-loop hooks | Jump is untargetable for its turns and lands; a Set strike fires on the first foe to act and not on a foe that already has; Thousand Spears (every foe) fires once per foe | No |
| **T10 Resurrection and lifesteal validation (E10, E11)** | `fallen` handling, hp restore, the end-of-fight list; `lifesteal` in the validator | A raised fighter never sees the fall screen; one that is still down at the end falls; the lifesteal share heals | No |
| **T11 Any-of and all-of prerequisites, percent power (E14, E15)** | `prerequisites_any`, `prerequisites_all`; `power: share`; `class_choice.py` and `reclass.py` read both | The validator accepts the three shapes; Elementalist needs all three; Archmage any of them; a share skill hits at the stated percent | No |
| **Content, one tree per step; each is reviewed and committed alone** | | | |
| **T12 Arcanist and the three mages** | Arcanist; Fire, Ice and Lightning Mage; Pyromancer, Cryosorcerer, Stormcaster; Elementalist; their spells and the elemental matrix; the Mend Touch removal | The Arcanist has no healing; each class has its starred core; every skill's `action`, `ability` and spell exist; names unique; each tree's class card renders | **Yes**; re-pin with reason |
| **T13 Spellblade, Runeblade, Archmage** | The three classes; Archmage's any-of prerequisite | As T12 | **Yes** |
| **T14 Warlock and Voidweaver** | The two classes | As T12 | **Yes** |
| **T15 Warder family** | Warder rework (healing leaves), Runesmith, Rune Master, Ward Knight, Ward Sovereign | As T12; which Warder spells were heals is audited | **Yes** |
| **T16 Enchanter family** | Enchanter, Illusionist, Phantasmist, Spellbinder, Dominator | As T12 | **Yes** |
| **T17 Fighter tree** | Fighter, Blade Dancer, Blademaster, Warbreaker, Sword Saint, Warlord of Blades, Dreadnought | As T12; each epic's signature skill is level-100 gated | **Yes** |
| **T18 Rogue tree** | Rogue (the merge), Shadowstalker, Shadow Lord, Fencing Master, Blade Virtuoso, Ranger, Deadeye and the rest of the tree | As T12; no Rogue skill sits on a removed id | **Yes** |
| **T19 Archer and Brawler** | Archer, Sharpshooter, Marksman, Warbow, Arrowstorm; Brawler, Juggernaut, Titan, Martial Artist, Grandmaster | As T12; the Archer is back row by its bow | **Yes** |
| **T20 Pikeman, Reaver, Sentinel** | The three and their branches, **without** Phalanx | As T12 | **Yes** |
| **T21 Clerics** | Order Cleric, High Priest, Saint; Chaos Cleric, Inquisitor, Grand Inquisitor; the Smite pair | As T12; Smite is declared once; the Saint's resurrection works with the fall screen | **Yes** |
| **Wiring** | | | |
| **T22 Action stubs and the create screen** | An action for every active skill (a label and a one-line description), the class pickers (create screen, class card, codex) with the nested groups | Every active skill has an action; every class appears in the create picker where it should | **Yes** |
| **T23 Format 13** | The migration of section 7 | The tests of section 7 | No |
| **T24 CPUs and the bar** | The `need` rules and `taste` check; the 100-day, 3-seed bar; class mix, deaths, population, brood | The tolerances of the G11 bar; the numbers go in this document | **Final re-pin** |
| **T25 Page pass** | Every screen that lists a class or skill, looked at at 1280 and 1024 | Page tests like `test_g11_page`; a look at each | No |
| **T26 Phalanx Spear and Phalanx Marshal (separate; Daryl has not seen the draft)** | The line of the 2026-12-26 draft, built as T20 builds a tree, and only after Daryl has read it | As T12 | **Yes** |

What can run at once: T2 to T4 are one thread; T6 to T11 can be built in parallel once T5 is in, except that E2 and E8 meet in the damage step in `combat.py`, so build E2 first. T12 to T21 each edit
`content/classes.yaml`, `skills.yaml`, `abilities.yaml`, `spells.yaml` and `actions.yaml`, so they are **sequential** and need the working tree's uncommitted edits to be committed first.

## 9. Risks

| Risk | What I would do |
|---|---|
| About 500 new skills with no numbers in the design | Numbers (mana, scale, training cost, spell levels) are set at a first pass per tree and measured by the family table, as G11 did with weapons; I would not set them by hand 500 times. I would build a generator for the **text** from the effect data, as G11's "Needs ..." line was, so descriptions and effects cannot drift |
| The Fighter tree drives CPU fights (50 swordsmen at day 0) | The bar in T24 measures it; the Fighter tree lands before Rogue and Archer so the largest population is retuned first |
| The CPU does not play stacks, stances or Jump | It does not have to; it must not break them. The score treats a skill with an unmet requirement as unusable |
| Mend Touch's removal leaves CPU casters without a heal | Measure in T24; the Cleric classes pick it up as CPU classes (they are combat caste and take the same `taste`), but whether CPUs choose a Cleric often enough was not measured |
| A rename that touches 100 test files | One mechanical step (T5) with an alias table, the suite run before and after, and no content change in the same commit |
| Digest re-pins hide a real regression | Each re-pin carries the reason and the old value, and the bar run is the real check, as for G10 and G11 |
| Reclassing now keeps everything, so a skill book of 60 greyed skills is unreadable | The skill book groups by tree and collapses the others; page work in T25. Not verified how long a list gets |
| A class can reach 100 with 150 skills on a fast run | Not measured; `max_level` is 100 and I did not check how fast it is reached |

## 10. Decisions for Daryl

| # | Question | Recommendation |
|---|---|---|
| D1 | Are the Spell book and Spell focus skills **core** or class skills? The tables in CLASS_TREES leave them unstarred, but D6 of G11 says any class's book lets you cast, and CPU casters change class | **Core**, as today. If they were class skills, an Arcanist who became a Fighter could not cast the spells in their book |
| D2 | What is a "tree"? | The basic class at the root: the **Arcanist tree includes** the mages, Spellblade, Warlock and the epics. The alternative (per branch) makes a Fire Mage's skills grey out when they go to Ice, which is probably not what you want, and doubles the grey text |
| D3 | "% of a basic blow" or the present stat x scale for the new skills' power | A share of the basic blow, so "140%" in the description is the number the fight uses. The old abilities keep their way until they are rewritten |
| D4 | About a dozen name collisions in the draft (section 5) | I propose a name for each, written into CLASS_TREES, for you to veto before the content steps |
| D5 | "Knocked down" has no meaning in the engine | Reword Hold Fast and Thick Skull to what the engine does (stun resist, "can't be made to act later"), not add a status |
| D6 | The family-spine core skills (17 martial, 15 arcane, others) | Keep them as they are for now; re-review once the trees are in |
| D7 | Order of the content steps after the engine | Arcane first (T12 to T16), then Fighter, Rogue, Archer, Brawler, Pikeman, Reaver, Sentinel, Clerics. I would put the Fighter before the arcane trees if the CPU bar matters more to you than the player's caster feel |

## 11. What I did not verify

- I built and ran nothing. Every behaviour in 3 and 4 is designed from reading the code and CLASS_TREES; the first real checks are the
  stub tests of T6 to T11.
- The **100-day class mix** and who dies by class. A baseline run was started and I did not read a result; T0 does it on three seeds.
- Whether the Order Cleric and Chaos Cleric will be chosen by CPUs often enough to cover healing. Whether any of the nine Warder spells
  are heals.
- The numbers: mana costs, scales, spell levels, class training costs, XP. None are in the design.
- Whether class level 100 is reachable, and so whether the epic signature skills are ever seen.
- The balance of about 300 martial and faith skills together; the family table of G11 covers weapons, not skills.
- Daryl's saves that I did not inspect (`level-up-pending.save`, `p1-character.save`), and old saves loading when no current content is
  given.
- The wording of "knocked down" and of a few trees' descriptions against what the engine does.
- The Phalanx draft: I took it as written and have not checked it against the Pikeman tree's numbers.

## 12. Build log

### T0 Baseline (2026-12-26, done)

- `tests/balance/before_g14_classes.json`: the per-class snapshot (225 rows: every class at levels 1, 10 and 30), made with `tests/balance/g11_baseline.py snapshot`. T5 (the rename) is held to it with ids mapped.
- `tests/balance/before_g14_classmix_{demo,alpha,beta}.json`: 100 days with `tests/balance/class_report.py`, from the content as it stood at 31a3767. Day 0 to day 100, combat people: demo 244 to 290, alpha 244 to 309, beta 245 to 338; deaths 114, 109, 113; famine events 7, 36, 41; brood creatures 5 to 40, 40, 41 (brood power 83 to 856, 84 to 895, 84 to 833); book holders at day 100: 15, 14, 16. Class mix on demo: swordsman 52 to 57, pikeman 47 to 65, brawler 33 to 58, sentinel 40 flat, blademaster 15, shieldwall 15, halberdier 14 flat. **No skirmisher, duelist, reaver, warder or enchanter is among the fourteen most common classes at day 0 or day 100 on any seed** (the report lists only the top fourteen; I did not read days 1 to 99), and conjurers are among them only on alpha at day 0 (10) and beta at day 100 (8). The report counts the top 14 classes and the total deaths; it does not split deaths by class, which T24 needs: I will add that to `class_report.py` before the bar run.
- Duplicated labels in the content at the start: 29 (before T1).

### T1 The name test (2026-12-26, done)

- `tests/test_k1_move_names.py`: `label_collisions` and four tests. Labels are compared as a player would tell them apart (case, "&" and punctuation do not make a different name). The declared exceptions live in `content/config.yaml` under `skills.shared_labels` with a cap and a reason: Spell Book (12) and Spell Focus (12) (the same skill on each caster class), Enhance (2) and Proclaim Heir (2) (the same move for two classes), Smite (2) (Daryl's exception for the two Clerics; no Smite exists in content yet).
- **Renamed (the older id keeps the name; "older" is the commit that first added the id, `git log -S`).** Every skill was added in 68c86eb and every spell and `*_identity` skill in f6ccb28, so the identity skills and the spells are the newer. Where two skills were added together (the last five rows) the class-specific one is renamed and the family or core one keeps its name:

| Id | Was | Now | Why |
|---|---|---|---|
| skill spellbinder_identity | Binding Word | Hushing Blows | the spell and the passive keep the design names |
| skill binding_word (passive) | Binding Word | Tightened Bonds | the design's level-1 Spellbinder passive; the spell Binding Word keeps its name |
| skill binding_pact (passive) | Binding Pact | Pledge Keeper | the spell Binding Pact keeps its name (the design has Master Binding at level 25; not mapped) |
| skill silver_chains (passive) | Silver Chains | Silver Tongue | the spell Silver Chains keeps its name (see the clash below) |
| skill mirror_image (passive) | Mirror Image | Unnoticed | the design's Illusionist level-10 passive; the spell Mirror Image keeps its name |
| skill false_path (passive) | False Path | Misdirection | the design's Illusionist level-25 passive; the spell False Path keeps its name |
| skill rune_ward (passive) | Rune Ward | Glyph Ward | the spell Rune Ward keeps its name; "Rune Guard" is the Runeblade's level-20 passive in the design (changed from Rune Guard, 2026-12-26) |
| skill stone_skin (passive) | Stone Skin | Tempered Hide | the spell Stone Skin keeps its name |
| skill warding_circle (passive) | Warding Circle | Shielding Presence | the spell Warding Circle keeps its name (see the clash below) |
| skill sovereign_ward (passive) | Sovereign Ward | Sovereign Guard | the spell Sovereign Ward keeps its name; "Sovereign Bulwark" is already the level-44 passive |
| skill void_veil (passive) | Void Veil | Void Step | the design's Voidweaver level-10 passive; the spell Void Veil keeps its name |
| skill enchanters_hymn (passive) | Enchanter's Hymn | Hymnist's Voice | the spell Enchanter's Hymn keeps its name |
| skill sweet_offer (passive) | Sweet Offer | Sweet Talk | the spell Sweet Offer keeps its name |
| skill spellblade_identity | Blade and Spell | Spellsteel | the design's level-1 passive Blade and Spell stays on the `blade_and_spell` skill |
| skill titan_identity | Colossus | Titanic Strength | |
| skill duelist_identity | Feint | Rattling Blows | the Fencing Master's active Feint keeps its name |
| skill skirmisher_identity | Hit and Run | Slip Away | |
| skill shadow_lord_identity | Lord of Shadow | Dread Presence | |
| skill illusionist_identity | Phantasm | Phantom Force | the design's passive Phantasm stays on the `phantasm` skill |
| skill fencing_master_identity | Riposte | Sapping Blows | |
| skill ward_knight_identity | Warden's Oath | Knight's Resolve | the design's passive Warden's Oath stays on `wardens_oath` |
| skill priests_devotion | Devotion | Sacred Duty | "Devotion" belongs to the Cleric's mechanic; the core `devotion` is now "Piety" |
| skill devotion (core, faith family) | Devotion | Piety | frees "Devotion" for the Cleric signature |
| skill courtiers_manners | Courtly Manners | Court Manners | |
| skill royal_kind_word | Kind Word | Royal Kindness | |
| skill pages_quick_hands | Quick Hands | Page's Hands | |
| skill shrine_vigil | Vigil | Shrine Vigil | |

  **First pass versus now (2026-12-26 review).** The first pass renamed the twelve *spells* because the older id was the passive. The design names those as spells (Binding Word, Silver Chains, Binding Pact, Mirror Image, False Path, Rune Ward, Stone Skin, Sovereign Ward, Void Veil, Enchanter's Hymn, Sweet Offer, Warding Circle), so each spell is back to its own name and the passive was renamed instead; the design's own passive names were used where the design already renamed that passive. "Priestly Devotion" became "Sacred Duty" so no two faith labels are near-identical.
  **Two clashes inside the design itself** (decide when T15 and T16 are built): Silver Chains is both a Spellbinder passive (level 18) and a spell; Warding Circle is a Warder passive (level 15) and a heal spell that moves to the Cleric. The spell holds the name for now; the passive is "Silver Tongue" and "Shielding Presence" until the design is settled.
  Only labels changed; no id changed, so no save, test or action is touched. Checked by script: no label is held twice except the declared shared labels (Spell Book, Spell Focus, Enhance, Proclaim Heir, Smite).
- **A thing to know for T21:** the Cleric's starred Devotion skill takes the name "Devotion" (the mechanic); the old core skill is "Piety".

### G13 (2026-12-26, built; T2 to T4 in one pass because they share the same few functions)

- **Model** (`skills.py`): `tree_root` (the basic class, cached per content), `is_core` (`role: core`, or a monster skill), `skill_line`, `in_tree(content, cls, sid)`, `line_label`, `tree_line`. A skill works in a class when it is core, or its class grows from the same basic class, or it is a family skill and the class has that family. Today's 592 class skills, 52 specialty family skills and 4 with both are all resolved; the 55 `role: core` skills and 317 monster skills are always on.
- **Greying:** `usable_now` gains the line check (it feeds passives, `skill_actions` and the fight menu); `unmet_line` gives the reason ("Needs the Swordsman line." or, for a family skill, "Needs a martial class."); `combat.combatant_of_person` locks the move with that reason; `skill_rank.passives_of` marks a passive of another line with `unmet`.
- **Keep:** `change_class` no longer calls `forget_specialties` (kept as a function that returns an empty list); nothing is forgotten, so upgrades and everything else wait for a return.
- **Screens:** the Skills window lists "From other lines" (a group per line, each skill "off" with its reason); the Skill book marks a skill the character holds and says when it is off (`skill_browse(..., player_id)`, `/api/skills/browse?player=`); the class card says what the change greys out and what it wakes (`progression.skill_changes`, sent as `skills` on the preview); the fight menu greys a move of another line with the line it needs; the designer's and builder's help texts and `docs/CLASS_DESIGN_GUIDE.md` now say what core and specialty mean.
- **Fight list (review fix):** a skill of another line is left out of the fight menu and out of the tab counts; the menu says "N skills from other lines are off. See Skills (K)." in one quiet line under the list (`seat.off_line`). A passive that is off is left out of the list too (`skill_rank.passives_of`). A skill locked for gear or weapon reasons still shows greyed with its reason.
- **Tests:** `tests/test_g13_tree_rule.py` (16); three tests that asserted forgetting were rewritten (`test_progression`, `test_advanced_classes`, `test_arcane_family`); `test_active_gear` and `test_skill_rank` name the line the skill needs. The full suite (RUN_SLOW=1, 15 shards) passes except `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`, which fails the same way at 31a3767 (checked in a clean worktree) and is not touched here.
- **Digests:** the age (`8593e12ab44f1e02` to `234f432e4d662ddc`) and the LOD day (`904d5f8eb739744b` to `fee48ebd5623c0a5`) moved; the scripted dungeon and the wild did not. The age moved by **text only** (T1: a priest's "draws on Devotion" is now "draws on Priestly Devotion"; the world state hash `599ece31497a2dc8` is the same before and after, and G13 does not move the age at all). The LOD day moved by T1 (`b6bd541abbc7c210` with T1 alone) and then by G13 as **new text lines only**: the militia draft sets a commoner's class directly (`rules.py`, `target.cls = MILITIA_CLASS`, not `change_class`), so a recruit now keeps their villager skills greyed out and ten lines "X lets go of Stubborn" or "of Market Sense" appear in the day; the npc power, xp, wealth, class and level of every person are identical with and without G13 (compared). CPython 3.13 and PyPy agree on the LOD value.
- **Consequences to know:** (1) a person who advances inside a line (a Swordsman who becomes a Blademaster) now **keeps every skill of the line**, where before the specialty skills were forgotten: a real power change for players and CPUs, small until class changes are common; (2) a person who returns to a line gets all of it back **at class level 1** (the skills they held, not the ones the level would give), as "kept for a return" asks; (3) the 52 family spine skills that are specialty grey out between families (martial and arcane), which is true to the rule and shows as "Martial skills" in the other-lines list; (4) a militia recruit loses the effect of their villager passives (Stubborn, Market Sense) where before they kept it; (5) the codex pages are static and cannot grey (there is no person), so nothing changed there.

### T5 Class ids (2026-12-26, built in two parts; only part 1 is done)

**Part 1 (done): `conjurer` to `arcanist`, `swordsman` to `fighter`, `skirmisher` to `rogue`.** Ids only; no content was changed.
- **What was renamed:** every whole-word `conjurer`, `swordsman`, `skirmisher` in `content/*.yaml` (except `actions.yaml`: two log lines that quote the *skill* label "skirmisher's cut"), `src/`, `tests/` and the balance tools. That covers the class keys, `class:` and `line:` fields, `spell_lines`, `prerequisites`, `world.yaml` people and the config rules. A word that is part of a longer id (`conjurer_spell_book`, `swordsmans_drill`, `skirmishers_cut`) is **not** touched: those are skill ids, which belong to the skills migration (section 7). The one exception is the three ids that carry the class id by convention (`{class}_identity`, read by `test_identity`): `swordsman_identity`, `conjurer_identity` and `skirmisher_identity` are now `fighter_identity`, `arcanist_identity` and `rogue_identity`. Skill and ability labels ("Swordsman's Drill") and the people's names ("Swordsman 48 of Capital") are text, not ids, and stay until T12 and T17 rewrite them. The class label on every screen follows the id ("Fighter", "Arcanist", "Rogue").
- **The spell line:** the line `conjurer` of `spells.yaml` is now the `arcanist` line (it is the same word in `spell_lines`); T12 builds the arcanist's spell list on it.
- **Alias table (temporary):** `roster.CLASS_ALIASES` and `canonical_class(cid, content)`: an old id given from outside (the create-character spec, `skill_browse`, `prerequisites_met`, `preview`, `class_tree`, `change_class`, `make_into`) finds its class. An id the content itself defines is left alone, so a world that carries old content keeps working on its own ids. `SKILL_ALIASES` and `alias_person(person, content)` rewrite a person's class and identity-skill ids (used by two migration tests for now; the save migration of section 7 will call it).
- **Not done here, on purpose:** the save migration (section 7). An old save keeps running on its own content and ids; running an old world on the *new* content needs the migration (the two tests that do so, `test_location_saves` and `test_positions`, rewrite the fixture's people with `alias_person` and take the current content, which is what the migration will do).
- **Checks:** (1) `tests/balance/g11_baseline.py snapshot --check tests/balance/before_g14_classes.json --map conjurer=arcanist,swordsman=fighter,skirmisher=rogue`: **225 rows checked, 0 differ**. The tool now gives a renamed class its old person id (`pid_as`): the stat rolls are seeded by the person id, so without it levels 10 and 30 differ by a few percent (this is the tool's own id, not the engine). (2) The suite before: the G13 tree passed apart from the old `test_adventuring` failure; after: see the list below. (3) The age run and the LOD day: with new names that sort where the old ones did, the world state hashes are the old ones (`599ece31497a2dc8`, `c286be1cf5f6149f`); with the shipped names they are `88e40b9e66c29a63` (power 9060.937 to 9060.327, treasury 1922.772 to 1922.748) and `c89be02e7918655c`. So the rename changes nothing but the **order** in which classes are walked (`reclass.options`, the guild's class draw, `sorted(content.classes)` everywhere): the same dice pick a different class.
- **Digests re-pinned (dated, with the reason in each file):** age `6e2a2eaf7f261eb3` to `2f83f0ee479e6e13`; scripted dungeon `ad61e7077c8094fc` to `851225f2f34cabc9`; LOD day `ce368c7c01d9948c` to `f19c4ee449a52050` (CPython agrees); wild `49c7db7fee60c912` did not move.
- **Tests that depended on the first class by id:** "the first combat class on the menu" was `blademaster` and is now `arcanist` (a caster with spell picks waiting). Seven test files (`test_dungeon_loop`, `test_instant_events`, `test_knowledge`, `test_lore`, `test_potions`, `test_sign_on_flow`, `test_starter`) and `tests/playtest/scripted_playtest.py` took it; they now name `blademaster`, so those tests and the scripted-dungeon digest are of the same hero as before. `test_dungeon_loop` also accepts the stop reason `party` (a follower caught up), since who is sent for depends on the roster order.

**Part 2: `skirmisher` and `duelist` into one `rogue` is T5b, below.**

### T5b The Duelist merges into the Rogue (2026-12-26, built; interim, T18 rewrites the Rogue's skills to the approved tree)

Rules (Daryl via the coordinator): the Rogue is the skirmisher record; its gear list is the union of both classes' lists; every Duelist class skill moves to the Rogue at its level; `rogue_identity` stays and `duelist_identity` is granted by no class; Shadowstalker and Fencing Master need Rogue 10; the Duelist class is removed and `duelist` resolves to `rogue`; martial basic goes from 7 to 6 until the Archer.
- **Class record:** `rogue` keeps the skirmisher's grades (STR C, CHA D), jobs (raid, hide), archetype (bandit), side (chaos) and `weapon_default`. `weapons` is `[light_martial, ranged, offhand, rapier, short_sword, dagger, war_fan]` and `shields` is `[light]`, so no Duelist kit is stranded. The starting kit is still the dagger (the first weapon is `light_martial`); the Duelist's rapier is in the list, not first (`test_gear_types`, `test_gear_vocabulary` now say dagger for the Rogue).
- **Skills:** the eight Duelist class skills (`duellists_poise` 1, `duellists_thrust` 3, `riposte` 6, `stranglehold` 9, `measure` 12, `fleet_step` 15, `counter_thrust` 18, `flourish` 20) are `class: rogue` at the same levels, in the Rogue's group; the skirmisher's eight are at 1, 3, 6, 9, 12, 15, 18, 20 too, so each of those levels now has two skills (kept, as told). the two Duelist actives (`duellists_thrust`, `stranglehold`) carry `requires_weapon: [light_martial, offhand]`, the Duelist's own default, because a Rogue's default also lists `ranged` and the merge must not widen them (`test_requires_weapon` found it). `duelist_identity` ("Rattling Blows") is **deleted**, not left classless, so nothing can grant it; `rogue_identity` ("Slip Away") is the Rogue's identity.
- **Prerequisites:** `shadowstalker` and `fencing_master` both need `rogue: 10` (Shadowstalker was skirmisher 8). Fencing Master's tree root is now the Rogue, so by G13 a Rogue's skills work in it.
- **Aliases:** `CLASS_ALIASES["duelist"] = "rogue"` and `SKILL_ALIASES["duelist_identity"] = "rogue_identity"`. `alias_person` now merges two old histories that became one class by keeping the higher level (a person with skirmisher 7 and duelist 11 is Rogue 11), and holds a skill once when two old ids became one. This is the alias part only; the save migration is T23.
- **Roster:** `TARGETS` martial basic 6 (total 71). The test says "72 again when the Archer arrives".
- **Tests:** `tests/test_g14_t5_ids.py` (4: the aliases, an id the content defines is left alone, the merge rules, the history merge). Tests that used `duelist` as a class now use `rogue`; `test_progression` asks for Rogue 10 for the Shadowstalker; the roster total is 71; the new-player card lists nine basic combat classes, not ten (`test_g8_engine` twice, `test_class_tree`).
- **Snapshot delta against T0** (`g11_baseline.py snapshot --out ... --map conjurer=arcanist,swordsman=fighter,skirmisher=rogue`; 222 rows now, T0 had 225): **only `rogue@10` and `rogue@30` moved**, and only by gaining the two Duelist actives, `duellists_thrust` and `garrote` (the "Stranglehold" move), in `abilities`; every number (HP, attack, armour, ward, speed, dodge, crit, mana, weapon bonus) is the same. `rogue@1` is unchanged (the Duelist actives start at level 3). `duelist@1`, `@10`, `@30` are gone (3 rows). **Shadowstalker and Fencing Master rows did not move**: the snapshot builds a person directly in the class, so a changed prerequisite or tree root does not enter it, and passives are not switched on in it, so the Duelist passives (the same level, in the Rogue's group now) add no number. No other row moved.
- **Digests:** none moved (age, dungeon, wild and LOD all pass unchanged): no CPU holds the Duelist class, and dropping it from the sorted class list does not change any draw in those runs.


### Label change (2026-12-26, Daryl via the coordinator)

- The Warder passive `rune_ward` is now **Glyph Ward** (it was "Rune Guard"); "Rune Guard" belongs to the Runeblade's level-20 passive in the design. Label only: no id changed. `label_collisions` is still empty (`tests/test_k1_move_names.py` passes).

### T6 Scoped buffs and stat-buff statuses (E1, E2) (2026-12-26, built; engine only, no content uses any of it)

- **The read-through (E1).** `combat.stat_mod(c, key, source, delivery)` is the one function that asks "what do the scoped passives and the stat statuses add to this stat for this blow?". `source` is `blow`, `skill` or `spell` (the `source` `strike()` already had); `delivery` is `melee` or `ranged`. A scope is `applies_to` (a list of sources) and `delivery` (a list); an empty or missing list covers everything. For an attacker the blow is its own; for a defender it is the blow it takes (so "+20% dodge against ranged" works). It returns exactly `0.0` for a fighter that holds nothing, and every reader only changes its number when the result is not zero, so a fighter with no scoped bonus is read exactly as before (same values, same draws).
- **Scopable keys** (`combat.SCOPABLE`): `attack`, `crit_chance`, `crit_damage`, `hit`, `dodge`, `block`, `armour`, `ward`. A passive skill that names `applies_to`, `delivery` (or, from T7, `per_stack`) is *scoped*: its scopable effect keys are left out of `passive_total` (so the flat totals do not count it) and come to the fight as `Combatant.scoped` entries (`skills.scoped_effects`). A scoped passive may only carry scopable keys (the validator says so). Unscoped passives are summed exactly as before, in the same order.
- **Where each key is read.** `attack`: in `strike` (after the weaken factor) and in a counter, and in `strike_estimate`. `crit_chance`: `_crit_of` in `strike`, the counter and the estimate (a crit still draws only when the chance is above 0). `crit_damage`: added to the crit's extra share. `hit`: `_hit_chance` gained `source` and `delivery` (the debuff roll in `use` passes them). `dodge`, `block`: `_dodge_of` and `_block_of` in `strike` and the estimate (each still draws only when the chance is above 0; a spell is still never blocked). `armour`, `ward`: a share of the target's own (`armour * (1 + mod)`), in `_after_defence`, which gained `source` and `delivery`. The player's estimate (`strike_estimate`, `ability_views`, the seat's blow estimates, and a foe's intent forecast) passes the blow's source and delivery, so what the player is shown is what the blow does.
- **The statuses (E2).** `attack_up`, `crit_up`, `dodge_up`, `hit_up`, `armour_up`, `ward_up`, `block_up` and the mirrors `*_down` (`combat.STAT_OF`, 14 in all). A mirror subtracts: a held `armour_up` 0.5 and `armour_down` 0.2 net to +0.3. `amount` is a share for attack, armour and ward (0.2 is 20% more) and points of chance for crit, dodge, hit and block (0.1 is ten more points). Each takes `amount`, `turns` and the optional scope in the effect (`{status: attack_up, turns: 3, amount: 0.2, applies_to: [spell]}`); the scope is a status parameter like a counter's `on`/`uses`. The stat statuses are **not** added to `STATUSES` on purpose: that list also makes the enchantment keys (`<status>_resist`, `_on_hit`, ...), and gear that gives "a chance to be stronger on a hit" is not a thing the design asks for. A monster phase may name one (the phase check accepts both lists). The `_up` ones are in `SELF_STATUSES` (a body part that gives one gives it to its holder).
- **One record a status.** A landing with a lower amount than the one held only refreshes the turns; a higher one replaces amount and scope. So two scopes of one stat (a spells-only and a skills-only attack buff) do not stack: the stronger holds. The design's buffs do not need both at once; a skill that wants two would take two stats. Said here so nobody is surprised.
- **Tape and page.** Statuses on the tape (`lineup`, `actor_after.status`, `status_after`, `targets[].statuses`) gain `amount` (and `applies_to` / `delivery` when scoped) for the stat statuses only; every other status entry is as it was. The log says "Test Rally leaves me with attack up 50% (spells only) for 2 turns." and "foe: armour down 50% for 3 turns." The fight page names the fourteen ("Attack up", "Armour down", ...) good or bad, and a chip's hover says "+50%, spells only". The one thing not shown: a stronger landing of a buff already held for as many turns does not make a new "gained" entry on the tape (the count of turns decides). It still counts in the fight.
- **Validation.** Skills: `applies_to` and `delivery` must be lists from the allowed words and belong to a passive. Abilities: a stat-status effect needs an amount above 0, turns of 1 or more, and valid scope lists. (The designer's status list, `designer.py`, is not taught the new ones; it is not used by the game.)
- **Tests** (`tests/test_g14_t6_buffs.py`, 26): every key up and down in a stub fight (attack, crit, dodge, hit, armour, ward, block); a "spells only" buff does not touch a blow or a skill, a "skills only" one does not touch a blow or a spell, a delivery scope reads the blow struck (ranged versus melee, and a ranged basic blow); the estimate agrees with the blow; landing, the stronger-wins rule, content parameters, a buff and a debuff ability in a fight, expiry on the tape and the lineup; a scope that never applies changes neither the log nor the final state of the random stream; a fighter with no dodge draws no die until it holds `dodge_up`; a person's own scoped passives (not in `passive_total`, in `scoped_effects`); the validator.
- **Digests:** none moved (age, dungeon, wild, LOD pass at their pins) with the T6 code.

### T7 Stacks (E3) (2026-12-26, built; engine only, no content uses any of it)

- **The counter.** `Combatant.stacks` (`{name: n}`, empty at the start of every fight) and `Combatant.stack_rules` (`{name: {max, hit, kill, heal}}`). A passive makes a rule: `stack: {name: bloodlust, max: 10, hit: 1, kill: 3}` (gains left out are 0). Two passives for one name add their gains and the larger `max` holds, so a later passive ("Endless Hunger: Bloodlust max 20") can raise the limit. `skills.stack_rules` reads the switched-on, not-replaced passives and the fight takes it through `combatant_of_person`.
- **Gain.** On a landed blow, skill or spell of the holder (`gain_for(c, "hit")`, in `strike` after the hit); on a kill (`take_hit`, when an attacker is known, so a fall to a bleed gives nothing; a kill by a counter counts for the one who countered); on a heal (an ability of kind `heal`, once per cast). A skill can also mark itself: `stack_gain: {combo: 1}` on an ability adds those stacks on top (for a damaging skill on each landed blow, for a heal once per cast). A stack the fighter has no rule for is not built, so a skill's mark does nothing for someone whose tree lacks the passive that makes the stack (it fits the G13 rule). The cap is the rule's `max`.
- **Spend.** An ability may be a finisher: `stack_spend: {stack: combo, per_stack: 0.35, count: all}` (`count` is `all` or a number; damage and heal abilities only). It spends the stacks first and its power is multiplied by `1 + per_stack * spent`; with none held it is a plain hit. The player's estimate, the heal number in the list and a foe's forecast use `spend_share`, which asks without spending.
- **Read.** A passive with `per_stack: name` and a scopable `effect` counts once per stack held (it is a scoped passive whose entry carries the stack; `stat_mod` multiplies by the count). That is the shape of "+2% damage per stack" and "+3% armour per combo stack"; "damage reduction per stack" will need a key of its own when the Brawler is built.
- **Decay.** Stacks end with the fight: `fight()` clears every fighter's `stacks` when it returns (so a Combatant that is reused in the next room starts clean). The per-turn fading of Bloodlust, the longer-lasting Combo of Inner Focus and similar are class rules for the tree builds, not this step.
- **Display.** The tape's `lineup` and `summon` fighters, `turn.actor_after` and `targets[].stacks_after` carry `stacks: [{name, n, max}]`, only for a fighter that can build any (so every existing event is unchanged). The fighter card shows "Combo 2/5" (a chip on a foe, in the stat line for your side).
- **Validation.** `stack` needs a name and a `max` of 1 or more and whole gains; `per_stack` and an ability's `stack_gain` and `stack_spend` must name a stack some passive makes; `stack_spend` has a `per_stack` above 0 and a `count` of `all` or 1 or more.
- **Tests** (`tests/test_g14_t7_stacks.py`, 18): gain on a hit up to the max; none on a miss; gain on a kill (and none for a fall to a bleed); gain on a heal; a marked skill adds on top; a stack nobody can build is not built; a finisher spends all, or `count`, and hits harder for each; a finisher with none is a plain hit; a heal can spend; the estimate and the list count the spend and spend nothing; per-stack armour and attack; the stacks are gone when the fight ends; the tape's lineup, turn and absence for a fighter with no rule; stacks that nothing reads change neither the log nor the random stream (no die drawn); a person's passives make the rules and the per-stack passive is not in the flat total; the validator.

### T6 and T7 follow-ups (2026-12-26, review by the coordinator)

- **Stat statuses are keyed by status and scope.** `Combatant.status` holds a stat status under `status_key(status, params)`: its name when unscoped ("attack_up"), and "attack_up@spell/" or "crit_up@skill,spell/melee" when scoped (the words sorted, so their order does not matter). So a spells-only `attack_up` from one ally and an all-blows `attack_up` from another are two records and both hold; `stat_mod` sums every record that covers the blow (0.2 for every blow plus 0.5 for spells reads 0.7 for a spell and 0.2 for anything else). Within one scope the old rule stands: a weaker landing only refreshes the turns, a stronger one replaces. A cleanse (`clear_status`) removes a status in every scope; the computer's "not on someone who already has it" check looks at the effect's own scope (`holds_status`).
- **Tape and page.** One entry for each record, each with its own `amount` and scope (the entry's `status` is the plain name). The fighter card now has a chip for each record and for each stack, on your side as well as on foes ("Attack up +20%, spells only 6", "Combo 3/5"); the hover pop lists them with the turns left, the stacks too. `play_server.py` (the PvP match view) shows `Combatant.status` as it is held, so a scoped record appears there under its key ("attack_up@spell/"); nothing reads it.
- **Estimate.** `strike_estimate` sums the records through `stat_mod`; a test holds two scopes and checks 17 for a spell and 12 for a blow of a base 10.
- **Looked at the live page** (a fight in the studio with a Combo passive and four held statuses injected into the content; 1280 and 1024): the chips and the pop read cleanly, green for a buff and red for a debuff, blue pop; the only amber on the page is the existing "Next/Acting" system bar and tag (direction C). The shots are in `C:/Users/Daryl/AppData/Local/Temp/to/u3/shots10/` (`fight_stacks_*.png`, `fight_hover_*.png`).
- **Tests added:** two scopes held at once (the `stat_mod` sums, a fight with two allies casting both, the tape carries both, the computer casts each once), the weaker/stronger rule inside a scope, the scope word order, the cleanse in every scope.

### T8 Hidden, guard variants, last stand, initiative and act twice (E4, E7, E8, E9) (2026-12-26, built; engine only)

They share the turn loop, so they were built together; each has its own tests. The new statuses (`combat.TURN_STATUSES`: `hidden`, `last_stand`, `act_twice`, `act_first`, `act_last`, `act_sooner`, `act_later`) are kept out of `STATUSES` for the reason the stat statuses are (the enchantment keys), are in `SELF_STATUSES`, and a monster phase may name them.

- **E4 Hidden.** `hidden` (`turns`, `amount` = the opener's bonus share). `taunted()` is the one place that decides who a single-target blow may pick (the computer's choices, a foe's plan check `holds`, a blow that ignores guards): it drops hidden fighters unless no one else stands. A controller (the player) that names a hidden foe is sent to a legal one (`fight` re-aims it); the seat is not offered one (`_seat_turn` and the target list of `ability_views` for a `one_enemy` move); an area move (`all_enemies`) still reaches it. The first attack from hiding, hit or miss, does `1 + amount` times its damage on every blow of that action (the estimate counts it) and ends the cover when the action ends; its own turns also run out as any status does, and an action that attacks nobody does not end it. A fighter hidden since the start of a fight with nobody else visible is a target again, so a fight cannot stall.
- **E7 Guard variants.** (a) *A guard of one ally* (Guard Ally): a buff aimed at one ally can carry `of: target` on a `guard` effect; the **caster** takes the status, with `for: <that ally's key>`, held under `guard@<key>` so it sits beside a guard of everyone and beside guards of other allies. (b) *Cover*: a guard may carry `chance` (0 to 1): it steps in that often; a guard with no `chance` rolls nothing, as before. (c) *A shield beside the ally*: the passive key `block_ally` (`Combatant.ally_block`) is the share of the holder's own block chance that also stops a physical, non-spell blow aimed at an ally of the same side; one die for each ally that has such a shield, drawn after the target's own block roll, and none when nobody has one. `take_hit` asks `guard_record(guard, ally)` (the one for that ally first, then the one for everyone) and `is_guard` (a guard is not itself guarded). The computer does not cast a guard-ally move on itself or on an ally it already covers. Aegis and "redirect all" are the existing guard of everyone.
- **E8 Last stand.** `last_stand` (`turns`): in the damage step (`take_hit`) and in a damage-over-time tick, hit points that would fall below 1 stay at 1 (a fighter already below 1 stays where it is; nothing is ever raised). It counts down by the holder's turns like any status and ends there; with its end the fighter can fall. It is not carried out of the fight. Two fighters holding it for 3 turns finish a fight in under 30 rounds (a test).
- **E9 Initiative.** `_rank` (the one place the order is made; the page, the tape and the seat read it) gains `act_first` (with the opening strike's tier: before everyone, then by speed), `act_last` (after everyone), and `act_sooner` / `act_later` (`amount` speed points more or fewer for the order only; the speed that decides hits and the haste share are untouched). Without any of them the key is the old one (a test compares 50 random groups with the old formula). The order is made at the round's start, so one gained in a round counts from the next.
- **E9 Act twice.** A fighter that holds `act_twice` as a round begins is given a second action straight after its first (the turn list is built with the entry doubled). The second action is the same turn: no second damage-over-time tick, no second count-down (a 2-turn `act_twice` lasts two rounds), the brace of the first is kept; it does not happen if the first never came (stunned or afraid) or the fighter has fallen; the fight can end on it. Each action is its own `turn` event on the tape. Haste, `act_first` and `act_last` set where the pair sits.
- **Tape and page.** A guard's entry carries `for` and `chance`; the page names the seven ("Hidden", "Last stand", "Acts twice", "Acts first", "Acts last", "Acts sooner", "Acts later") and a guard chip says "covers Tess" or "covers every ally, 50% of the time".
- **Validation.** A guard effect's `chance` is above 0 and at most 1; `of: target` belongs to an ability aimed at one ally; a turn status needs turns of 1 or more.
- **Tests** (`tests/test_g14_t8_turns.py`, 32): hidden (not targeted while another stands; targeted when alone; an area blow reaches it; the opener's bonus and the end of cover on a hit and on a miss; it expires; a controller's aim is redirected; the seat's lists; the estimate); guard (everyone, one ally only, `chance` 0, 1 and 0.5, no die for a guard with no chance, Guard Ally cast once for each ally and never twice for one, a cleanse removes it, a shield's `ally_block` covers an ally and never a spell, no die when nobody has one); last stand (clamp, ends and the fighter falls, damage over time, never raises, two of them finish in under 30 rounds); initiative (the old order unchanged, first and last, sooner and later move the order only, first beats haste); act twice (two actions in a round in a row, once-a-round ticks and a count-down by the round, under haste and last, a stun costs both, the second can end the fight and a fallen fighter takes none); the validator.
- **Not in this step:** the Cover and Aegis *skills*, Sword Saint's "act twice next turn" grant and the rest are content (the trees); "Knocked down" (E13) is wording, not an engine piece.

### T8 note: the seat's target list

`_seat_turn` first dropped fallen foes from the list it hands the seat, as well as hidden ones. That changed seated fights (a seat that picks `enemies[0]` no longer wasted blows on a fallen foe) and moved `test_room_choices` camp-kit outcome. It now drops only hidden living foes and keeps the list otherwise as it was. Dropping fallen foes from the seat list is a separate fix, not made here.

### T9 Jump and Set (E5, E6) (2026-12-27, built; engine only, no content uses either)

Both are abilities with a new key; the ability's own numbers (`stat`, `scale`, `type`, `effects`, `reach`, `lifesteal`, `stack_gain`) are the blow. They hold a **stance** on the fighter: `combat.STANCES = ("airborne", "set")`, kept out of `STATUSES` and `TURN_STATUSES` (a monster phase cannot grant one) and counted down by their own rules, not by `end_turn`. Both are cleared when the fight ends.

- **E5 Jump.** `jump: {turns: 1|2, no_counter?: bool, rest?: share}` on a `damage` ability aimed at `one_enemy` or `all_enemies`. Using it pays the cost and counts the use, strikes nothing and gives the caster `airborne` (turns = its own turns until it lands; the target it chose is remembered). The caster is **out of reach** until it lands: `taunted()` drops it (so no computer or controller picks it, a foe's plan re-aims), `group_of` leaves it out of an area blow, `ability_views` leaves it out of the targets, the seat's list and a controller's aim are redirected as for a hidden foe, and a guard in the air does not step in. Each of its turns: `jump turns` 2 spends the first in the air (an `airborne` action on the tape, "is still in the air"), and the turn it lands is its action: the same ability is used again with `land=True` (no second cost, not counted twice, the tape event carries `landing: true`), on the foe it chose or, when that foe has fallen or is out of reach, the weakest in reach; on every foe for an `all_enemies` ability. `no_counter` (Aerial Mastery's "can't be countered") is passed to `strike` for every blow of the landing: no counter answers a dodge or a hit. `rest` (Dragonfall's "500% on one foe and 150% on the rest") is a share of the landing's power that every other foe takes (0.3 for 150 of 500). The second action of an act-twice round is never spent in the air. If every foe is in the air, the other side passes its turn (a foe plans nothing, a computer holds, a controller's blow does nothing); nothing breaks.
- **E6 Set.** `set: {turns: n, every?: bool}` on a `damage` ability whose target is `self`. Using it strikes nothing now: the caster takes `set` (the ability, `every`, the round, who had **already acted** this round, and who it has struck). As a fighter's turn begins (after its damage over time, before its stun and fear check) each foe of it that holds a Set and is not stunned, afraid or in the air strikes it with the ability's blow (`strike`, so a miss, a dodge, a block, a counter all work as for any blow), and the strike is its own event on the tape (`reaction: "set"`, the holder as actor, written before the foe's action). A Set does not strike a foe that had acted before it was taken **in that round** (it does from the next); a Set that is not `every` is spent on the first foe; `every` strikes each foe once a round (a foe that acts twice is struck once, on its first action). A strike that kills takes the foe's action from it, a strike with a `stun` effect takes its turn (Bulwark of Steel), a stunned or hidden foe is not struck. `turns` is counted as the holder's own turn begins (1: the rest of this round and the foes that act before the holder next round; 2: one round more). A computer does not take a Set again while it holds one; the ability list gives a Set no estimate (it strikes later).
- **Validation.** `jump` needs `turns` 1 or 2, a damage ability aimed at one or all enemies, `no_counter` a bool, `rest` above 0 and at most 1 (one enemy only); `set` needs `turns` of 1 or more, a damage ability aimed at self, `every` a bool and no `stack_spend`; an ability is not both.
- **Page.** `screen_combat.js` names the two statuses ("In the air", "Set") with a hover detail ("out of reach; lands in 1 turn", "strikes the first foe to act" / "every foe that acts"), a line for each new event ("X is in the air", "X's Test Set catches Y", "X comes down with Jump on Y"). Not looked at in the live page (no content has a Jump or Set yet), JS syntax checked only.
- **Tests** (`tests/test_g14_t9_jump_set.py`, 27): take-off and landing at 200%; a jump of two turns; out of reach of a blow, an area blow, a guard's cover, a computer's plan and a controller's aim and the list; every foe in the air; a landing on every foe; `rest`; a fallen target; `no_counter` against the same landing without it; act-twice; the stances end with the fight; a Set strikes the first foe, not one that had already acted, one part-way through a round, every foe once (and an act-twice foe once), its turns, a computer's restraint, a kill, a stun, a stunned holder, a stunned or hidden foe, a foe's own Set, the list view, the tape; the validator.
- **Digests:** none moved (the new code runs only for an ability that has the keys).

### T10 Resurrection and lifesteal (E10, E11) (2026-12-27, built; engine and validator only, no content uses either)

- **E10, what makes it safe for the fall screen.** After a fight, `expedition` (and the other fight callers) write `Result.hp` onto each person and a person at 0 is downed, then rolls for death or gets the fall screen (`fall.begin`). Nothing reads a fall from the middle of the fight. So the only thing a raise has to do is leave the fighter standing, and off `Result.fallen`, when the fight ends: **a fall counts only when the fight ends** (Daryl, 2026-12-26) is that, by construction. The tape still shows the fall and then the raise; `outro_of` clears a fighter's `fell` flag when a later event of the tape says `revived`, so the outro table does not say "Fell" for one who stood up (the next fall of it sets it again).
- **Raise by an ally.** `revive: {share, once?}` on a `heal` ability aimed at `one_ally` or `all_allies`. `one_ally`: the target must be a fallen ally of this fight (the list offers only those; the view says "No ally has fallen." when there is none); the heal part is skipped, it is the whole of the ability. `all_allies`: the living are healed as ever and every fallen ally is raised (Ascension). A raised fighter: is taken off `fallen`, loses the kill credit (`killers`) and, if a foe, the loot its fall gave; stands at `share` of its best hit points (at least 1) with its statuses and stacks cleared; the tape entry says `revived`. A summoned creature is gone for good and is never raised. `once` makes it once a fight for the caster (`Combatant.spent`, cleared at the fight's end; the log says "X has no more of Y this fight." and the view "Once a fight, and it has been used."); it is spent only when someone was raised. The computer raises the most powerful fallen ally first (the one with the most best hit points times attack) before it does anything else, and not at all when no one has fallen. A foe plans its move at the end of its last turn (existing behaviour), so a foe healer raises in the round after the fall, not in the same round.
- **Self-rise.** The `rise` status (`turns`, `amount` = share; a turn status, so a monster phase may name it): when its holder would fall (a blow or a damage-over-time tick) it does not; it rises once at `amount` of its best hit points with its statuses cleared (`rise` is one of them, so it is once). Phoenix's "rise once at half HP" is `{status: rise, turns: 50, amount: 0.5}` on the caster. A second fall counts.
- **E11 lifesteal.** The ability key `lifesteal` (a share of the damage it lands) was read by the engine and checked by nothing; the validator now needs a share above 0 and at most 1 on a damage ability. `lifesteal` is now in `combat.SCOPABLE`, so a passive can give it to skills only ("skills heal for 5% of the damage", `applies_to: [skill]`) or to ranged blows: `strike` adds `stat_mod(attacker, "lifesteal", source, delivery)` to the gear's and the ability's. An unscoped passive with `lifesteal` (one exists, `content/skills.yaml`) counts exactly as before.
- **Validation.** `revive` needs `share` above 0 and at most 1 (and `once` a bool) on a heal aimed at one or all allies; `rise` needs an `amount` above 0 and at most 1 and turns of 1 or more.
- **Page.** `screen_combat.js`: "Will rise" status, "rises" in the hit line, a "Rises" float, and the fighter is up again on the page (`down` cleared). JS syntax checked; not looked at in the live page (nothing in the content raises yet).
- **Tests** (`tests/test_g14_t10_raise.py`, 13): a fallen ally raised and absent from `Result.fallen`; the tape shows both the fall and the raise; the outro does not say it fell; one still down at the end falls (and the outro says so); `once`; the computer's choice and its restraint; an all-allies raise heals the living; a raised foe gives back its loot and kill; a summoned creature is not offered; the list and its reasons; rise (a blow, a second fall, a bleed); lifesteal of an ability, of a skills-only passive (not a plain blow); the validator.
- **Digests:** none moved (age, dungeon, wild and LOD pass at their pins with T10 and T11 in).

### T11 Any-of and all-of prerequisites, percent power (E14, E15) (2026-12-27, built; no content uses either)

- **E14, three shapes.** A class asks for classes in exactly one of three ways: `prerequisites.classes` (as ever; one class for an advanced or epic class, two or more for a hybrid, and all of them are needed), **`prerequisites_all`** (a class-level key: `{class: level, ...}`, every one needed; the Elementalist's three mages) and **`prerequisites_any`** (the same shape, any one will do; the Archmage's "any element mage at 25"). Both new keys need two or more classes (one class is the plain shape), sit beside `prerequisites` (which still carries `equipped` and `kills`), and the validator refuses a class that uses two ways, a class that does not exist, a level that is not a whole number of 1 or more, and an advanced or epic class that names a class of the wrong tier. The old rule "an advanced or epic class needs exactly one class of the tier below" stays for the plain shape; the any-of and all-of shapes are how an epic class (Archmage, Elementalist) asks for several advanced ones.
- **One reader.** `progression.class_needs(spec) -> ({class: level}, "all" | "any")` is the only place that knows the three shapes (it does not fail on a malformed value; the validator refuses those). Everything that read `prerequisites.classes` asks it: `prerequisites_met` (an any-of class says "needs one of: Zz Fire level 25 (you have 24), ..."; an all-of class names the first it lacks, as a hybrid does), `prerequisite_gaps` (one row for each missing class of an all-of class; one `class_any` row with its `options` for an any-of class), `class_children` (a class leads to the classes that name it in either shape, ordered by the level asked), `class_root` (the first class named), `class_tree` (each node gains `needs_mode`, "all" or "any"), the codex's prerequisite lines and unlock tree, the creation screen's parents and lines, and the validator's checks of class names and families. `reclass.next_steps` (the desk, and what `class_choice.pick` weighs a computer's choice by) reads `class_children`, and the desk's and the computer's gates are `prerequisites_met`, so both follow with no change of their own; a test runs both on a real world.
- **Not done:** the class designer (`designer.py`, `designer_export.py`) does not edit the two new keys; it is not used by the game.
- **E15, power as a share (D3).** `power: 1.4` on a damage ability: it hits for 140% of the fighter's own basic blow (`Combatant.attack`, which already holds the weapon, strength and the passives), so the number in the description is the number the fight uses. It replaces `stat` and `scale` (the validator wants one or the other, and `power` above 0 on a damage ability only). The scoped attack buffs, crit and the rest apply as to any blow; the damage-type boost, the spell focus and the weapon bonus do not (they are what `stat` and `scale` use, and the basic blow has them already). `ability_power` returns it, so a foe's forecast, the list's estimate and the computer's choice all read it; `explain.ability` writes the formula "basic blow 20.0 × 1.4". The old abilities keep stat and scale until they are rewritten (D3).
- **Tests** (`tests/test_g14_t11_needs.py`, 12): the validator accepts the three shapes and refuses six bad ones and the old exactly-one rule; the Elementalist needs all three (and one level short is refused); the Archmage any one (the class a person is in counts at its level); the gap rows; `class_children`, `class_root` and the tree's `needs_mode`; the codex words; the desk (`next_steps`), the computer's `pick` and `prerequisites_met` on a real world; a share skill hits at 140% of a basic blow of 20 whatever its stats and might; the list's estimate reads it; the validator checks `power`.
- **Digests:** none moved. Targeted run for T9 to T11: the T6 to T11 test files, the class, codex, creation, progression, combat and seat tests, and the name check, 404 passed; the four digest tests (age, dungeon, wild, LOD) pass at their pins. The full suite has not been run on the T9 to T11 tree.

### T12 Arcanist and the three mages (2026-12-27, built; first content on the engine of T6 to T11, plus the engine the element trees needed)

- **Approved.** Daryl approved the T12 spells and all 22 of the picks below on 2026-12-26, so they are decisions, not open questions: the Lightning Mage's spell is "Lightning Lance" (`lightning_bolt` is a monster ability); the Spell Book texts drop "Each upgrade adds one more." (no upgrade exists); `arcanist_identity` (Spark Mind) is gone; new element spells carry `level: 1` and an optional per-spell `level:` override exists; Meteor Shower and Glacial Nova moved to the Pyromancer and Cryosorcerer; Elemental Weapon takes the element of the last spell cast (fire if none); freeze costs turns like a stun, shock is a 25% chance each turn to lose it (`combat.shock_stun`), Deep Chill 25% to freeze for a turn; Rising Heat is a `grow` buff (+5% a turn, cap 25%); Storm Surge is a lightning-spell stack (+5% each, max 5); Ball Lightning and Storm Lord strike a random foe, then again at the start of the next 2 turns; Frozen Time reuses `airborne`; Prismatic Shield is 20% of max HP and bursts into three elements; Tri-Bolt and Prismatic Ray are three strikes at 40% each, only the first can miss; Elemental Storm picks a random element and status per foe; Eternal Winter is a `sure` debuff with no damage and Heaven's Wrath chains 50%; pierce applies to spells only; Elemental Harmony is a typed `resist_up` plus a typed attack boost; Mana Tap restores 10% of max mana and makes the next spell cost 50% more; Elemental Cycle gives nothing on the first spell; Convergence is all three elements within 3 rounds for +20%; Cauterise is a Pyromancer heal; buff spells carry scale 0.3; the Elementalist's Spell Book text lists its five lists. The numbers (scales, mana, durations) are first-pass values, not balanced.
- **Review fixes (2026-12-27).** `conjurer_identity` is out of `SKILL_ALIASES`, and `roster.alias_person` now drops any skill id the content no longer defines (test: a person holding `conjurer_identity`). A class is named by its label ("Learn Elementalist at the guild desk") in the card (`progression.preview` label), the busy line (`activities.start_lesson`), the action labels (`rules.py`), the offer and level events (`cycle.py`, `offers.py`). The snapshot rerun with the old person ids for the Fighter and Rogue shows only: the Arcanist's ability list, the Spellblade's lost Mend Touch, the Rogue's T5b abilities (`duellists_thrust`, `garrote`), the Duelist rows gone (T5b) and the new classes' rows; the Fighter rows are identical to T0.
- **Full-suite run on the T12 tree (six parallel chunks of the 272 test files, `RUN_SLOW=1`), what it found and what was done.** Seven more test files assumed the old shapes: `test_no_stat_gates` (one `prerequisites.classes` entry; now `class_needs`), `test_identity` (every combat class holds `{class}_identity`; the eight T12 classes are rebuilt on the class trees with a starred core and no identity passive, so they are exempt, and a test checks that they hold none), `test_roster` (total 78: was 71), `test_services` (a class is named by its label in the lesson's busy line; and the town's Arcanist now holds a level 1 Spell Book whose two spell picks are a prompt that stops every skip, so the lesson test clears them), `test_start_level` (same prompt: an Arcanist made at level 1 has two spell picks pending), `test_enchant_effects` (the registry check now also accepts the stat, turn, element and stance statuses, which are kept out of `STATUSES` on purpose). The LOD digest moved once more, to `cea33b989f723002` (was `8129b506d0d28a47`), for the event wording alone ("reached level 3 as a Fire Mage"): with the old wording patched back in it is `8129b506d0d28a47`.
- **A failure that is not T12's:** `tests/test_adventuring.py::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger` (no `guild` event in 60 cycles of seed `guild-age`) fails the same way on the committed T11 tree (`5aab8ce`, `git archive`), with the pre-T12 content on the T12 engine, and with three seeds; it is not caused by T12.
- **Classes.** The Arcanist (basic, no healing: `mend_touch` is gone), the Fire, Ice and Lightning Mage (advanced, `arcanist: 10`, spell lists `[arcanist, <mage>]`), the Pyromancer, Cryosorcerer and Stormcaster (epic, their mage at 25) and the Elementalist (epic, `prerequisites_all`: the three mages at 25). Each has a Spell Book, its starred core (`role: core`, three to five skills), the signature skills of the CLASS_TREES.md tables at their levels, element crits, and a level-100 active (Sunfall, Absolute Zero, Heaven's Wrath, Phoenix, Eternal Winter, Storm Lord, Prismatic Ray; each a unique spell: `spell: true`, with its action in `actions.yaml`). Counts: Arcanist 7 skills, each mage 7, each epic 7 (the Elementalist 6); spells: Arcanist 7, each mage 7, Pyromancer 7, Cryosorcerer 7, Stormcaster 6, Elementalist 5. Skill and spell texts follow the description voice (fact lines, "Replaces", "Costs N mana").
- **Engine added for them** (`combat.py`, tested in `tests/test_g14_t12_engine.py`, 31 tests; nothing in it is read by a fighter that holds none of it):
  - **Scopes by damage type and by a status on the foe** (`types`, `foe_has`, on scoped passives, stat statuses and stack rules); two new stat statuses, `thrift` (a share off spell cost) and `resist` (a share of damage shrugged off, typed by `types`), so `STAT_OF` holds 18.
  - **Spell cost** in one place (`spell_cost`): thrift by element, Elemental Cycle, `spell_free`, `spell_dear`; `spell_swift` makes the caster act again.
  - **Freeze and shock** as statuses that cost turns (shock is a chance each turn, `combat.shock_stun`: 0.25); passives that make statuses last longer, shock stun more, freeze slow, burn spread (Wildfire) and ice on a slowed foe freeze (Deep Chill); `burn_on_hit`, `shock_on_hit`, `burn_on_struck`, `shock_on_struck`, `slow_on_struck`, `thorns`, `evasive`, `next_hit_less`; `infuse` (the next blows become an element).
  - **Ability shapes:** `elements` (several types in one cast: Tri-Bolt, Prismatic Ray, Elemental Storm), `consume` (uses up a status: Combust, Shatter Point), `chain` (Heaven's Wrath, which chains half its blow to the other foes; the Chain Lightning spell is a plain all-enemies hit), `storm` (keeps striking: Ball Lightning, Storm Lord), `sure` (cannot miss or be dodged: Eternal Winter), `restore_mp`, `self_effects`, a heal that cleanses, a shield worth a share of best hit points that bursts into three elements, Frozen Time (the caster leaves the fight for a turn, through `airborne`), `grow`/`cap` on a buff (Rising Heat), resistance pierce (`<type>_pierce`, spells only), Convergence.
  - The validator, the fight tape words (`screen_combat.js`) and the codex effect words know the new keys. **Not done:** the class designer (`designer.py`) is not taught them (it is not used by the game).
- **Tests** (`tests/test_g14_t12_arcane.py`, 32): the Arcanist has no healing; each class has exactly the skills, levels and core of the design tables; every active skill has its action, its ability and its spell; each class holds exactly the spells of its list; names are unique; the prerequisite shapes; the class card, the codex page and the tree for each class; Fuel the Flame's cost cut, the element passives on a Pyromancer, and Sunfall in a real fight. The class gate, class tree and roster tests were updated for the all-of shape (`class_needs`) and the roster target `combat/arcane` is advanced 9, epic 7 (was 6 and 3); `test_cpu_spells` now expects a computer Arcanist to learn a damage spell and a buff (it has no heal).
- **Digests moved, all three that walk classes** (the wild digest holds): age `4a44e1b2512dc347` (was `2f83f0ee479e6e13`), dungeon `19ee6cd1713629e8` (was `851225f2f34cabc9`), LOD `8129b506d0d28a47` (was `f19c4ee449a52050`). **Proved to be the content only:** with the T12 engine and the content files as they were before T12 (skills, spells, classes, abilities, actions from before), the three old digests come back exactly. The new classes enter the id-ordered class choice and the guild draw, and the Arcanist's skills and spells changed. Re-pinned with the reason in both digest tests.
- **Combatant snapshot** (`tests/balance/g11_baseline.py`, 3 levels, starting kit, against `before_g14_classes.json`): the Arcanist's stats are identical to the old Conjurer's at levels 1, 10 and 30 (same growth, same stat rolls); only its ability list moves (Mend Touch gone; the spell picks are seeded, so Mage Ward and Flame Bolt appear in other rows). The seven new classes have rows of their own (starting kit of a person who started in the class; their first two spells come from the Spell Book picks). The Spellblade moves by the same Mend Touch removal at level 30.
- **Shots** (`u3/shots10/`, 1280 and 1024): the Arcanist's Class window (Spell Book, Arcanist's Training, Elemental Attunement, Spell Focus, Elemental Guard), a Fire Mage's Class window at level 30 (Spell Book, Kindled Soul, Fuel the Flame, True Flame, Spreading Fire, Inferno), and the class cards of the Fire Mage, Pyromancer and Elementalist with their trees (the Elementalist hangs under each of its three mages). No page errors.
- **Targeted run:** the class, codex, creation, progression, spell, skill, seat, combat, designer and T6 to T12 tests, 591 tests, 7 failed on the first run (the five pre-T11 shape tests above, `test_cpu_spells`, the roster check); all fixed and rerun green (41 tests). The four digest tests pass at the new pins. The full suite has not been run on the T12 tree.

# Class design guide

Every field a class needs, what it means, and what the game does with it. Read it with the designer open
(`python simulate.py designer`). Each field there has a tooltip that points back to this guide. The rules are taken
from the code as it is now; where the code does not yet enforce something, this guide says so.

Use the example classes (fighter, knight, swordsmaster) and the brood line in the designer's Load examples as
references for each part.

---

## 1. Identity

| Field | What it means | Used by |
|---|---|---|
| **Id** | The class's name in the data: lower case with underscores. The codex derives its display name from it. | Everything that refers to the class |
| **Family** | The group the class belongs to: martial, arcane, faith, labor or social. Classes in a family share **core skills**, which are kept when a person changes class. | Skill learning, reclass legacy, trainers |
| **Caste** | The broad group of the person: **laborer** (the land and trades), **noble** (rule, faith and learning), **combat** (fighting for coin or power). Monsters have **no caste**. | Recruitment, adventurers, guilds |
| **Tier** | **basic**: anyone who meets the general rules. **advanced**: needs prerequisites and a living trainer of its family. **epic**: the top tier, reached from advanced classes, also needs a trainer. **hybrid**: spans two families. No class uses hybrid yet. | Training (`adventuring.train`) and trainer checks (`retirees.trainer_for`) |
| **Side** | Which way the class leans in the order and chaos balance: order, chaos, or none. | Goddess blessings (`progression.decide_blessing`) |
| **Archetype** | The job the class does in the world: its **drives** (what its people want) and the **actions** they may take. A class with no archetype does no work of its own. | The world's decisions for each person |
| **Training cost** | Coin a trainer charges to change into the class. Blank uses the default (20). | Guild training |

## 2. Stats

Six stats. Each person has a value for each, and the value decides what they can do.

| Stat | What it drives |
|---|---|
| **STR** (strength) | Physical damage: basic blows with martial weapons, and abilities that scale with it. Also counts toward the might of a fight. |
| **DEX** (dexterity) | Speed (part of it, blended with WIS), to-hit, ranged physical damage. Light weapons can use DEX instead of STR, whichever is higher. |
| **CON** (constitution) | Hit points: the more CON, the more HP. |
| **INT** (intelligence) | Arcane and void damage, and the mana pool for classes that use INT as their mana stat. Staves and orbs scale with INT. |
| **WIS** (wisdom) | Healing, wards against magic, and part of speed. Mana for classes that use it (the default). |
| **CHA** (charisma) | Rally (lifting a side), morale, recruiting and persuading, and social effects. Rings and bracelets: the bracelet adds CHA. |

**Grades.** Each stat has a grade that sets how fast it grows each level: **A** (fastest), **B**, **C**, **D**,
**E**, **F** (slowest). The rate per level for each grade is set in `config.yaml`:

| Grade | Growth per level |
|---|---|
| A | 0.50 |
| B | 0.35 |
| C | 0.25 |
| D | 0.15 |
| E | 0.10 |
| F | 0.05 |

A class has all six grades. Pick them to match the class's role: a knight is B in STR and CON, a mage is A in INT.

**Stat ceiling and limits.** No stat grows past 999. A class change keeps 5% of a person's stats from before the change
(`progression.retained_stats`).

## 3. Gear

### Wear slots

A class lists the slots its people wear gear in. There are eleven slots:

| Slot | Holds |
|---|---|
| **head** | Helmets |
| **torso** | Body armour: light, heavy or robes |
| **arms** | Gauntlets |
| **waist** | Belts |
| **legs** | Greaves |
| **boots** | Boots |
| **cape** | Cloaks |
| **left_hand** | Shields and orbs |
| **right_hand** | Weapons and staves |
| **accessory_1** | A ring (adds INT) |
| **accessory_2** | A bracelet (adds CHA) |

### Gear categories

Each category goes in one slot and counts as a kind of gear. The **scale** is how much the category counts toward the
wearer's combat value, relative to its material.

| Category | Slot | Kind | Scale | Notes |
|---|---|---|---|---|
| martial_weapon | right_hand | weapon | 1.0 | Scales with STR. Slashing. |
| light_weapon | right_hand | weapon | 0.8 | Scales with STR or DEX, whichever is higher. Piercing. |
| staff | right_hand | focus | 1.0 | Scales with INT. Arcane. |
| orb | left_hand | focus | 0.8 | Scales with INT. Arcane. |
| shield | left_hand | armour | 0.8 | Counts as armour. |
| heavy_armour | torso | armour | 1.0 | |
| light_armour | torso | armour | 0.7 | |
| robe | torso | armour | 0.5 | |
| helmet | head | armour | 0.4 | |
| gauntlets | arms | armour | 0.3 | |
| belt | waist | armour | 0.2 | |
| greaves | legs | armour | 0.3 | |
| boots | boots | armour | 0.3 | |
| cloak | cape | armour | 0.2 | |
| ring | accessory_1 | trinket | 1.0 | Adds INT (0.25 of its value). |
| bracelet | accessory_2 | trinket | 1.0 | Adds CHA (0.25 of its value). |

Materials: iron, mythril, brood_parts, gems, wool. Each item is also graded (F to A) and gets a quality roll.

### Gear fields on a class

- **Wears**: the slots this class wants filled. A person is fully equipped when every listed slot holds gear (the
  default is right hand and torso). The list sets what the person looks to fill and what counts as ready; it does not
  stop them wearing gear in other slots.
- **Proficient with**: the categories the class is trained in. Gear outside these is used at an **unskilled** rate:
  weapons count for 70% of their value (`unskilled_weapon`), armour for 50% (`unskilled_armour`).
- **Forbidden** (set in the class data, not yet in the designer): categories the class cannot use at all. Thieves cannot
  wear heavy armour or a shield; archmages cannot wear heavy or light armour, a shield, or a martial weapon.

### Gear conditions on skills

A skill can require gear to be worn for it to work: **any** (no condition), **none** (no gear needed), **focus**
(a staff or orb), **light_weapon**, **shield**, **heavy_armour**.

## 4. Mana

- **Mana stat**: the stat that sets the mana pool. Default WIS.
- The pool is `base + per_point × stat`, times the class's **mana multiplier** (default 1). Base 4, per point 0.4
  (`config.yaml` `mana`). A class with a mana multiplier above 1 is a caster.
- Mana regenerates 2 per cycle, up to the pool. Rest at a guild, inn or safe room restores it.
- A passive with a mana toggle holds that mana while it is switched on, so it is not spent on actives.

## 5. Learning and experience

- **Jobs**: the action tags that earn this class experience. A tag is a kind of act, such as `order`, `chaos`, `raid`,
  `hunt`, `knowledge`, `crime`, `economy`, `recruit`, `rule`, `wealth`, `defense`, `hide`, `preserve`. A class that
  does its own job earns full experience (1.0). Work outside its jobs earns 0.1 for routine acts, or 0.5 for dangerous
  ones (`outside_job`, `dangerous_outside_job`).
- **Any action**: a class that learns from everything it does, not only its jobs (the villager).
- **Experience multiplier**: scales all experience for the class. Default 1.0.
- **Faith**: a goddess favours acts on her side. Experience for those acts rises by 20%, and falls for opposed acts.
  A blessing adds more either way.

Experience per action is 1, then multiplied by threat (low 1, medium 5, high 20), the job factor, faith, and the
class's multiplier.

## 6. Prerequisites

A class with prerequisites is advanced or epic. Each prerequisite is checked when a person asks to take the class.
Basic classes leave them empty.

| Key | Meaning |
|---|---|
| **classes** | The gate. An **advanced** class names exactly **one basic class** and the level a person must have reached in it ("Swordsman level 8"); an **epic** class names exactly **one advanced class** and a level reached in that. The level counts if reached at any time in their life, or in the class they are in now. There is no separate character-level minimum (Daryl, 2026-12-11); `validate_content` refuses a `level` key, a second class and a class of the wrong tier. A refusal reads "needs Swordsman level 10 (you have 6)". Special (royal) classes are not taught and have none. |
| **equipped** | Gear categories the person must be holding in their right hand. The check is the category, not an item. |
| **kills** | Kills the person must have made with each weapon category. Counted over their life. |

Advanced and epic classes also need a living trainer of their family (see the tier row above).

## 7. Skills

A skill is something a person learns. Each one has an owner, a kind, and what it does.

### Owner

| Owner | Who learns it |
|---|---|
| **A class** | Only that class. These are the class's **own** skills. |
| **A family** | Every class in the family, as a **core** skill. Core skills are kept on a class change. |
| **A monster line** | Monsters on that line, at the stage named. |

Balance rule: about **two thirds** of a class's skills come from its family, and one third is its own.

### Kind and what it does

- **Passive**: works all the time while switched on. Has an **effect** (below). It may have a mana toggle (its **mana** field),
  and it can have a gear condition.
- **Active**: used as an action in a fight. Has an **ability** (below), costs its **mana** each time it is used, and is also the
  basis of a world action (what the person does outside a fight). See the note on abilities below.

### Effect keys (passives)

An effect is a key and a value. The value is a **share**: 0.05 means 5%. Passives add together.

| Key | What it does |
|---|---|
| **strength** | Adds to might in every fight: abilities and basic blows. |
| **attack** | Adds to attack when the person attacks. Keep this for **martial classes and spellblades**. |
| **defence** | Adds to defence (armour, and dodging). |
| **per_ally** | Adds defence for each other defender who has the same skill (shield wall). |
| **rally** | Lifts the person's side when they lead, scaling with charisma above 15. |
| **craft** | Raises the grade of what they make, some of the time. |
| **recruit** | Adds to the chance a commoner joins them. |
| **persuade** | Adds to the chance a persuasion works. |
| **ward** | Adds to the ward against magic. |
| **damage types** (fire, ice, lightning, poison, arcane, void, force, radiant, necrotic, psychic, slashing, piercing, bludgeoning) | Adds to the damage of that type's abilities. |

### Role

- **Core**: kept through a class change. Family skills are core.
- **Specialty** (the default): works only in its own line (G13). In another line it stays in the book, greyed out, its passive off and its move locked, and it wakes if the person returns.

### Structure fields

- **Level**: the level the person learns it. Monster skills take their level from their stage instead.
- **Stats above**: stats the person must be strictly above to learn it.
- **Other skills known first**: a chain. Each skill can need the one before it.
- **Upgrade of**: the skill this one replaces once learned. The base stops applying. Used for II and III versions.
- **Choice slot**: skills sharing a slot are alternatives. Learning one closes the others.
- **Core passive**: advanced classes have one core passive, their signature.

### The skill curve

The target progression, from the design brief (the designer and the skill audit check against it):

- A **core** skill at level 1, and another every 10 levels.
- An **active or passive** skill every 3 levels.
- An **upgrade** every 4 levels.
- An advanced class's first **active** at level 20.
- An **epic** skill at level 40.
- An advanced class's core skill and an epic skill at level 80.
- A **legendary** skill at 99, and an advanced legendary at 100.

The designer's **Skills by level** table lists, for each class, which skill is learned at which level. Each skill's own
level must match its row; the designer warns when they differ.

## 8. Abilities (fight effects of active skills)

An active skill points at an ability, which says what happens in a fight. Abilities live in `abilities.yaml`.

| Field | Meaning |
|---|---|
| **Kind** | **damage** (hurts the target) or **heal** (restores hit points to an ally). |
| **Damage type** | Physical types (slashing, piercing, bludgeoning) are cut by **armour**. Elemental, arcane and spirit types are cut by **ward**. |
| **Stat** | The stat the damage is built from. |
| **Scale** | Damage is stat × scale, then times the user's strength and element bonuses. 1.0 is one times the stat. |
| **Target** | one_enemy, all_enemies, one_ally, all_allies, self. |
| **Mana** | Spent each time it is used. |
| **Effects** | Statuses it applies on a hit. |

### Statuses and what their amount means

| Status | Turns | Amount |
|---|---|---|
| stun | the turns it lasts | not used: the target loses its next action |
| bleed | turns | damage each turn |
| burn | turns | damage each turn, and extra from fire |
| poison | turns | damage each turn, stacking |
| slow | turns | share of speed lost (0.3 is 30%) |
| haste | turns | share of speed gained |
| weaken | turns | share of attack lost |
| vulnerable | turns | extra share of damage taken from every type |
| shield | turns | damage absorbed before hit points |
| regenerate | turns | healing each turn |
| fear | turns | not used: cannot attack, may only defend or flee |
| charm | turns | not used: attacks its own side |
| silence | turns | not used: cannot use abilities |
| blind | turns | not used: the hit chance is reduced |
| taunt | turns | not used: must be attacked, and must attack the taunter |
| mark | turns | extra share of damage on the next hit |
| guard | turns | not used: takes the damage aimed at an ally |

Root is listed in the design but does nothing until there is movement.

### Abilities and actions

An active skill has three layers: the **skill** (what can be learned), the **ability** (what happens in a fight) and the
**action** (what the person does in the world, which the game generates for each active skill). The designer writes
new abilities into the draft's abilities section.

## 9. Archetype

The archetype sets what the class does in the world: its **drives** (weights for what people want, such as order,
wealth, power, knowledge, territory and security) and its **risk taken**, and the **actions** it may take. Pick an
existing archetype (see the designer's list). A new archetype is a separate piece of work.

## 10. Reclass, legacy and death

- **Changing class**: a person may move into a class whose prerequisites they meet, and whose trainer exists if it is
  advanced or epic. Training costs coin.
- **Every skill is kept (G13); specialties of another line are greyed out.** Stats keep 5% of their prior value.
- **Legacy**: each reclass into a class adds one legacy level to each family the class names (the Sacred Armsman names two), for everyone who has changed class
  into it; the bonus is the sum over the families of the person's class. Legacy adds to attack and strength in fights.
- **Death in a fight**: a fallen fighter has a 1-in-3 chance of dying if they have never reclassed. Each reclass lowers
  the chance (1-in-5 after one, 1-in-6 after two, and so on).
- **Note**: `progression.reset_level` (5) is in the config but nothing reads it, so the game does not yet enforce a
  minimum level before a reclass. This needs a decision before it can be built.

## 11. Checklist for a new class

1. **Id** and **family**, then **caste**. A family and a caste must agree with the class's job.
2. **Tier**. Basic needs no prerequisites. Advanced and epic need at least one prerequisite and a family trainer.
3. **Side**, if the class should lean toward order or chaos.
4. **Grades**: one letter for each stat, matching the role.
5. **Mana stat** and **mana multiplier**, if the class casts.
6. **Wears** and **proficient with**: the slots and categories the role uses.
7. **Archetype**, if the class does work in the world.
8. **Jobs** (the tags that earn it experience), or **any action** if it learns from everything.
9. **Training cost**, for advanced and epic classes.
10. **Prerequisites**, for advanced and epic classes.
11. **Skills by level**: which skill arrives at which level, respecting the skill curve. About two thirds should come
    from the family, and one third should be the class's own.
12. **Core passive** for advanced classes.
13. For each active skill: an ability, its mana, and its gear condition.
14. Check the designer's warnings: missing levels, skills that do not exist, and level mismatches.

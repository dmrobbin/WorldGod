# Class redesign: goal and roster targets

> **Superseded for the combat trees (2026-12-26).** Daryl's tree sessions of 2026-12-18 replaced this roster for the
> combat classes: see `docs/CLASS_TREES.md` (Arcanist and the elemental mages, Fighter, Rogue, Archer, Brawler, Pikeman,
> Reaver, Sentinel, the Clerics). This document still frames the non-combat castes until their own sessions (G18).

Status: **goal agreed in principle; open points marked below need the user's decision.** This document sets the target
shape of the class roster, the family rules, and the engine work the redesign needs. It replaces the existing roster.

Owners: **Miyabi** owns the content (classes, skills, abilities, actions, the designer). **Yanagi** owns the engine
(family rules, prerequisites, succession, tests). Each side tells the other before changing the other's files.

The first class line to follow is the reviewed example in `PROPOSED_ARCANE_CLASS_LINE.md` (Conjurer, Warlock,
Voidweaver). It is the model for skill schedules, ability tables and the shape of a line. Its skill IDs and its
family-core skills are proposals until they are built.

## 0. Decisions (made by Yanagi, on the user's delegation)

The user handed the open points to Yanagi to decide. These are the decisions, and they override section 5 where they differ.

1. **"2/1 basic classes"** (Arcane advanced) means two advanced classes per basic class: six.
2. **Rounding** of "1 per N" counts is **up**. This matches the four epic martial classes the user chose.
3. **Faith:** advanced is one per two basics (three); epic is one per two advanced (two).
4. **Hybrid tier:** not used. The two mixed martial basics are basic. The hybrid tier stays in the engine but no class uses it.
5. **Succession:** the rules in section 4 are adopted as written. The engine implements them (Yanagi).
6. **Multiple families:** no class names a second family directly. A second family comes only from an inherited required skill (section 3).
7. **Live roster swap:** one batch. The new roster is complete and validated in `content_staging/`, then it replaces `content/`. The swap is rehearsed on a copy first.

## 0.1 The full roster (72 classes)

Counts are the number of classes in each cell. Named classes are the proposals below; Miyabi may rename within the rules.

| Caste | Family | Basic | Advanced | Epic | Total |
|---|---|---|---|---|---|
| Combat | Martial | 7 (3 STR, 2 DEX, 2 mixed) | 7 | 4 | 18 |
| Combat | Arcane | 3 (INT conjurer, WIS warder, CHA enchanter) | 6 | 3 | 12 |
| Noble | Social | 5 (3 CHA, 2 WIS) | 3 | 3 | 11 |
| Noble | Succession | 3 generic nobility | prince, princess | king, queen | 7 |
| Noble | Faith | 6 (3 WIS, 3 CHA) | 3 | 2 | 11 |
| Labor | Labor | 1 (villager) | 6 | 6 | 13 |
| **Total** | | **25** | **28** | **18** | **72** |

Each advanced class names the basic it grows from, and each epic names the advanced class it grows from. Prerequisites stay within the caste.

**Arcane (Combat):**
- Basic: conjurer (INT, exists in staging), warder (WIS), enchanter (CHA).
- Advanced: warlock and spellblade (from conjurer); runesmith and ward_knight (from warder); illusionist and spellbinder (from enchanter).
- Epic: voidweaver (from warlock), archmage (from spellblade), ward_sovereign (from ward_knight).

**Social (Noble):**
- Basic: bard, herald, courtier (CHA); scholar, steward (WIS). Bard moves from laborer to noble here.
- Advanced: troubadour (from bard), spymaster (from courtier), magistrate (from steward).
- Epic: court_composer (from troubadour), lord_spymaster (from spymaster), chancellor (from magistrate).

**Succession (Noble):**
- Basic: young_noble, landed_squire, court_page.
- Advanced: prince, princess, each from a Succession basic.
- Epic: king, queen, each from the advanced heir class.

**Faith (Noble):**
- Basic: priest, shrine_keeper, acolyte (WIS); preacher, missionary, cantor (CHA).
- Advanced: high_priest (from priest), inquisitor (from acolyte), evangelist (from preacher).
- Epic: saint (from high_priest), grand_inquisitor (from inquisitor).

**Labor (Labor):** unchanged. Villager, six advanced, six epic, all in the Labor family.

**Martial (Combat):** unchanged. Seven basic, seven advanced, four epic.

## 1. Principles

1. **Every class belongs to a family.** A family is a group of classes that share core skills. A class can belong to
   more than one family (see section 3).
2. **The caste sets the broad role**: Combat (fighting), Noble (rule, faith and learning), Labor (work). Monsters have no
   caste and are designed as lines (`monsters.yaml`), not classes.
3. **Tiers follow the family.** Basic classes are open to most people. Advanced classes need a prerequisite and a
   living trainer of their family. Epic classes need advanced prerequisites and a trainer.
4. **Skills follow the 2/3 rule.** About two thirds of a class's skills are family skills, and one third are the
   class's own.
5. **Mechanical identity at every tier.** Each class is recognizable by what it does in a fight or in the world.

## 2. The target roster

Counts are the number of classes in each group. "Basic" and so on name the tier.

### Combat caste

| Family | Basic | Advanced | Epic |
|---|---|---|---|
| **Martial** | 7: 3 STR-based, 2 DEX-based, 2 mixed or hybrid | 1 per basic class (7) | 1 per 2 advanced classes (about 3-4) |
| **Arcane** | 3: 1 INT-based, 1 WIS-based, 1 CHA-based | 2 per basic class (6) | 1 per 2 advanced classes (3) |

### Noble caste

| Family | Basic | Advanced | Epic |
|---|---|---|---|
| **Social** | 5: 3 CHA-based, 2 WIS-based | 1 per 2 basic classes (about 2-3) | 1 per 2 basic classes (about 2-3) |
| **Succession** | 3 generic nobility | Prince, Princess | King, Queen |
| **Faith** | 6: 3 WIS-based, 3 CHA-based | open (not yet specified) | open (not yet specified) |

### Labor caste

| Family | Basic | Advanced | Epic |
|---|---|---|---|
| **Labor** (all classes in the caste share it) | Villager | Farmer, Healer, Hunter, Innkeeper, Smith, Tailor (6) | 1 per advanced class (6) |

Totals if the table is followed: 7 + 3 + 5 + 3 + 6 + 1 = 25 basic classes; 7 + 6 + 2-3 + 2 + 6 = 23-24 advanced
classes; 3-4 + 3 + 2-3 + 2 + 6 = 16-19 epic classes. About 65 classes in all, before any hybrid tier.

## 3. Family rules

### Multiple families

A class may belong to more than one family. Its skills then include the core skills of every family it belongs to.
This is not yet supported by the engine: `classes.<id>.family` is a single value, and core skills, legacy and trainers
all read it. **Engine change required (Yanagi):** a class may name a list of families. Core skills, legacy and trainer
lookup must each handle a list.

### Prerequisite skills pass their family on

When a class requires a skill from a previous class, the new class **inherits the family of that skill**. For example,
a Knight that requires Shield Stance (a Fighter skill, family Martial) takes Martial as a family, so a person who
reclasses keeps their Martial core skills. **Engine change required (Yanagi):** prerequisite checks and the class
change must add the family of each required skill to the new class.

### Shared families

- Every class in the Labor caste is in the **Labor** family.
- Every class in the Succession group is in the **Succession** family.
- Faith and Social are separate families, and their classes are not shared with the other castes.

## 4. Succession (open: decision needed)

The Succession family needs rules that the engine can run. The brief asks for a rule where the highest-level prince
automatically becomes king when the king dies. **Proposed rules, for the user to confirm:**

1. A realm has at most one **King or Queen** at a time (epic, Succession family).
2. The **heirs** are the living **Prince or Princess** (advanced, Succession family) of that realm.
3. When the monarch dies, the **highest-level living heir** becomes the monarch. A Prince becomes King; a Princess
   becomes Queen. Ties go to the heir who has been a Prince or Princess longest, then to the lower id.
4. If there is no living heir, the **highest-level living Succession member** becomes the monarch. If there is none,
   the throne is vacant until one is made. A vacant throne is an event in the chronicle.
5. A monarch's class change is a normal class change, so core Succession skills are kept and specialties are lost.

Open points for the user: whether a Queen must be a Princess (the sex of a person is not tracked by the engine, so this
proposal uses the class name only); and whether a vacancy should be filled by a faction rather than left empty.

## 5. Open points for the user

1. **"2/1 basic classes"** under Arcane Advanced. This plan reads it as 2 advanced classes per basic class (6 total).
   Confirm, or say what it should be.
2. **Rounding** where a count is "1 per 2" and the base is odd (Martial Epic, Social Advanced and Epic). This plan
   rounds down; confirm.
3. **Faith Advanced and Epic.** No counts were given. Propose them, or leave Faith basic-only for now.
4. **Hybrid tier.** Section 2 has 2 mixed or hybrid basic martial classes. Confirm the hybrid tier is used for these,
   or they are basic classes with mixed stats.
5. **Succession rules** (section 4).
6. **Multiple families** (section 3). Confirm a class may belong to more than one family, and which classes should.

## 6. Engine work (Yanagi)

| Item | Where | Status |
|---|---|---|
| Classes with a list of families | `content.py` (`families`), `skills.py`, `retirees.py` | done |
| Prerequisite skills pass their family to the new class | `content.py` (`_families`) | done |
| Succession: heirs, the monarch change, and vacancy | `succession.py` (`_royal`), with the mapping in `roster.py` | done (tests in `test_royal_succession.py`) |
| Roster validator: counts per caste, family and tier must match section 2 | `roster.py` (`problems`) and `test_roster.py` | done (staging is still incomplete) |
| Gear conditions on active skills, which I enforced this session | `skills.py`, `combat.py` | done; full suite pending |
| Root status (listed, does nothing) | `combat.py` | not started; no content uses it |

## 7. Process

1. **Backup.** Done: the current content is in the scratchpad at
   `content_backup_pre_redesign` (every content YAML file).
2. **Agree the open points** in section 5 with the user.
3. **Miyabi removes the current roster** and builds the new one from section 2, starting with the Arcane line in
   `PROPOSED_ARCANE_CLASS_LINE.md`.
4. **Yanagi builds the engine work** in section 6, so the new content can use it.
5. **Each batch** is validated with `validate_content`, the roster validator, and the full test suite before it is
   counted as done.
6. **Tests that encode the old roster** (many class tests use specific old classes) are rewritten by Yanagi against the
   new roster, not restored.

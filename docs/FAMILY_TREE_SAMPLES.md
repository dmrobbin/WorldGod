# Shared family tree: samples for review

Status: samples for review. Nothing here is in content or the engine. Names, levels and the core skills are from
`content/skills.yaml` and `content/classes.yaml`. The web layout is a proposal (see docs/SKILL_TREE_OPTIONS.md,
version B).

## How a sample works

- **The spine:** the family's core skills, in level order. Everyone in the family shares them.
- **Branches:** each class's own skills, hung off the spine. A class starts at its first own skill and grows out
  from there.
- **A node needs a connection:** a point can only go to a node next to one already owned.
- **Choices** (a level-27 pair, for example) close the other side for good.

## Sample 1: martial family

**Spine (shared by all 18 martial classes):**

| Level | Core skill | Note |
|---|---|---|
| 1 | Fortitude | Start |
| 4 | Drilled | |
| 6 | Hardened Blows | |
| 8 | Shield Discipline | |
| 11 | Veteran's Grit | |
| 21 | Battle Honour | |
| 31 | Iron Constitution | |

**Branches (samples from three classes):**

- **Juggernaut** starts at Unbroken and Unstoppable (both level 1), then grows into Juggernaut's Momentum (16),
  Crushing Weight (18), Juggernaut's Smash (20), Hide of Iron (22), Ground Shaker (25), Rampage (28) and Stonewall (31).
- **Blademaster** starts at Blade Mastery and Cutting Edge (both level 1), then Swift Cut (10), Blade's Edge (14),
  Parry Riposte (17), Blademaster's Strike (20), Steel Discipline (23), Blade Storm (27) and Unbroken Edge (30).
- **Sentinel** starts at Sentinel's Stance and Watch (both level 1), then Sentinel's Bash (3), Line Holder (8), Shield
  Wall Drill (10), Rooted (12), Steady Breath (15), Shield Rush (18) and Iron Guard (20).

**What a reviewer should look at:**
- Do the three branches feel different from each other, when they share the spine?
- The Juggernaut and Blademaster both have a level-1 pair. Is that a good start?
- Is the spine too heavy? Seven shared skills out of about 30 is a third of the tree.

## Sample 2: arcane family (for contrast)

**Spine (shared by all 12 arcane classes):** Attunement (1), Focused Mind (3), Keen Insight (6), Arcane Ward (9),
Mana Well (11), Spell Mastery (21), Arcane Wisdom (31).

**What it changes:** the arcane spine is about mana and focus, not weapons, so the branches look different. Spellblade
and Warlock branch into their own spell lines. The level-27 choice pair (Storm Brand or Arcane Brand) would sit on a
spellblade branch, not the spine.

## Sample 3: labour family (for contrast)

**Spine (shared by all 13 labour classes):** Honest Work (1), Hardy (11), Community (21), Old Hands (31).

**What it changes:** the labour spine is only four skills, so each trade has a long branch of its own. The
blacksmith's crafting skills sit on the blacksmith branch, not the spine.

## Things the samples show that need a decision

1. **Spine length.** The martial spine has seven skills, the arcane has seven, the social has seven, and labour and
   faith have four. Should they match?
2. **Starting pairs.** Several classes start with two level-1 skills. Should a class always start with exactly one?
3. **Shared core, class depth.** Do you want a class to be able to reach into another family's spine at all? Path of
   Exile allows it; the current content doesn't.

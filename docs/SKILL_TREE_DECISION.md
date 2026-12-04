# Skill tree decision

Status: decided (Daryl approved the direction). The three open questions are provisional, since Daryl hasn't answered
them. No content changes are made by this note.

## Decision

**Version B, the shared family tree, with Version C's clusters used as grouping inside it.**

- Each family (martial, arcane, labour, faith, social) shares one tree. Its core skills form the spine that every class
  in the family learns. Each class grows its own branch from a starting skill.
- Within a family's tree, skills are grouped into clusters, in the way Version C groups them, so progress is visible in
  chunks.
- A point can only go to a node connected to one the person already has (Version B's rule).

See `docs/SKILL_TREE_OPTIONS.md` for the trade-offs of each version, and `docs/FAMILY_TREE_SAMPLES.md` for the samples.

## Provisional defaults for the open questions

| Question | Provisional default | Why |
|---|---|---|
| Spine length: should families have the same number of shared skills? | Keep the current lengths. Martial, arcane and social have seven, labour and faith have four. | Changing them is a content change, and nothing has been approved for that yet. |
| Starting pairs: should every class start with exactly one skill? | Keep the current starts for now. Don't force one skill. | The same content question. A rule can be set once the trees are being built. |
| Cross-family reach: can a class reach into another family's spine? | No. Each class stays within its own family. | This keeps families distinct, and matches the current content. |

## What changes when the defaults are confirmed or changed

- **Confirmed:** the trees can be built from the current content, with no content changes.
- **Changed:** the content for the affected families would need updating (spine length or starting skills), and the
  affected classes would be re-checked.

Daryl's answers to the three questions will replace these defaults. Until then, the defaults hold.

## T19 brief: data shape for the skill screen

Status: spec for review. Built from fields the content and engine already have. The only gap is clusters (see the end).

### 1. The tree, one per family

```
family_tree
  family:        "martial" | "arcane" | "labor" | "faith" | "social"
  spine:         [node]            family core skills, sorted by level then id
  classes:       [class_branch]    every class whose family matches

class_branch
  class:         class id           e.g. "juggernaut"
  label:         display name
  tier:          "basic" | "advanced" | "epic"
  start:         [node id]          the class's level-1 skills (its entry points)
  clusters:      [cluster]          the class's own skills, grouped (see below)

cluster
  id:            string
  label:         display name
  nodes:         [node]             sorted by level then id

node
  id:            skill id           e.g. "rampage"
  label:         name
  kind:          "passive" | "active"
  level:         int                the level it is learned at
  requires:      { level?, stats?: {STAT: value}, skills?: [skill id] }
  choice:        string | null      the choice group it belongs to (e.g. "spellblade_27")
  upgrade_of:    skill id | null
  family_core:   bool               true for spine nodes
  mp:            int                for actives
  description:   string
```

Each node's `requires` is the existing `requires` block in `skills.yaml`. A stat requirement means "above this value"
(the engine's rule). A skill requirement means the person must already know it.

### 2. What a player has learned

```
progress
  skills:        [skill id]         person.skills
  learned_at:    {skill id: int}    person.skill_levels (the level each was learned at)
  spell_picks:   int                unspent spell book picks
  focus_picks:   int                unspent focus picks
  known_spells:  [spell id]         person.known_spells
```

A node is **learned** if its id is in `skills`. It is **available** if its level is at or below the person's level,
its stat and skill requirements are met, and it's not closed by a choice (see §4).

### 3. Clusters

Clusters are not in the content. **Decided by Daryl:** group a class's own skills by level band: 1 to 10, 11 to 20,
21 to 30, 31 to 40, and so on. The screen computes the bands from each skill's level, so no content field is needed. A
cluster is open once the person has learned the first node in it.

### 4. Choice groups

- A choice group is the set of nodes with the same `choice` value.
- Learning one node closes the others in the group for good.
- The closed nodes stay on the screen. They're shown dimmed, with a lock and the name of the node that was taken.

### 5. Mock: one class and one player's progress (D1 layout)

```
+--------------------------------------------------------------+
| Turn strip: (not shown on this screen)                        |
+--------------------------------------------------------------+
| ‹ Back · Martial · Juggernaut                                 |
| Juggernaut · skills   (learned 9 of 16)                       |
|  ✓ 1   Fortitude                      spine    passive        |
|  ✓ 1   Unbroken                       start    passive        |
|  ✓ 4   Drilled                        spine    passive        |
|  ✓ 6   Hardened Blows                 spine    passive        |
|  ✓ 16  Juggernaut's Momentum          cluster  active · 4 MP  |
|  ▸ 18  Crushing Weight   <- next      cluster  passive        |
|    20  Juggernaut's Smash             cluster  active · 6 MP  |
|    28  Rampage                        cluster  (example row)  |
|    31  Stonewall                      cluster  passive        |
+--------------------------------------------------------------+
```

The mock uses example progress and example values (the learned count, and the mana costs are illustrative, not checked
against the content). The next node is marked. Nodes above the player's level are shown but dimmed. Choice groups aren't
in this mock: the only ones today are the Spellblade's and the Troubadour's, shown in §6.

### 6. Choice groups on the screen (recommendation)

- **Show both sides at once.** The two options sit side by side as one row, with each one's effect and mana cost.
- **Learnable side:** full brightness, with a "Choose" action.
- **Closed side:** stays visible, dimmed, with a lock and "Closed: took Storm Brand". It isn't removed, so the player can
  see what they gave up.
- **Before the choice is open** (below level 27): the row is shown as locked, with its level.
- The choice group applies to `spellblade_27` (Storm Brand, Arcane Brand) and `troubadour_27` (Crowd Favour, Ballad of
  War).

### 7. Gaps found

- **Clusters:** no field in the content. See §3.
- **Spine list:** the spine isn't a list in the content. It's the nodes with `role: core` and a `family` value, so the
  screen has to collect them.

No content changes are needed for the rest of the spec.

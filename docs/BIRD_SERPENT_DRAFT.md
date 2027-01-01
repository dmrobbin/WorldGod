# Bird and serpent lines: draft for review

Status: **BUILT (T54, 2026-12-31; what differs from this draft is listed in docs/MONSTERS_G12.md section 21).** APPROVED shape (Daryl, 2026-12-31: petrify single-target on the Basilisk, multi-target on the Medusa with a full-board petrify at level 100; the Basilisk, Gorgon and Medusa count as bird and serpent; 10 Abomination slots; Medusa and Abomination in dungeons only). Skills are for Daryl's review before the build (T54, after the control rework T53). The skills assume the control rework (docs/CONTROL_REWORK.md): **stagger** (acts last, deals less), **fear** (attack or defend only, deals less) and **petrify** (loses the turn, takes less damage; reserved for these new stages).

## 1. The shape

```
  [D] Adder (serpent) ──┐
                        ▼
  [D] Cockatrice ──► [C] Basilisk ──► [B] Gorgon ──┬──► [A] Medusa
        │                                          │
        └─────────► [C] Manticore ──► [B] Chimera ─┴──► [A] Abomination
```

How it sits in the content (each line is a straight chain; a jump to another line is a branch):

| Line | Stages | Change |
|---|---|---|
| `evil_chicken` (bird) | Evil chicken E → Cockatrice D → Basilisk C → **Gorgon B** → **Medusa A** | the Chimera leaves this line; Gorgon and Medusa are new |
| `manticore` (bird, new line) | **Manticore C** → Chimera B → **Abomination A** | new line; the Chimera moves here, with its skills unchanged |

Branches:
- Cockatrice branches to `manticore/manticore` (the choice at D: petrify and weight, or fire and poison).
- Gorgon branches to `manticore/abomination` (the second road to the Abomination).
- Adder branches to `evil_chicken/basilisk`, alongside its branch to the Baby dragon.

## 2. Engine changes

**a. `targets: N`** on an ability: it hits N different enemies (drawn at random from the living, fewer if fewer stand). Today an ability hits one enemy or all of them. The Medusa's multi-target gazes use it.

**b. "Any one of" requirements**

A stage has one requirement list today, so a stage with two parents can't be reached from both. Add `requires_any: [ {…}, {…} ]`: the monster qualifies if it meets any one block. Used by:

| Stage | Road 1 | Road 2 |
|---|---|---|
| Basilisk | from the Cockatrice: Lv22, age 3, WIS 11, CON 9, knows Petrifying Gaze | from the Adder: Lv22, age 3, DEX 11, CON 9, knows Adder Venom |
| Abomination | from the Gorgon: Lv50, age 6, STR 17, CON 16, knows Trample | from the Chimera: Lv50, age 6, STR 16, WIS 14, knows Chimera Breath |

## 3. The new body: Abomination

A new monster category, `abomination`, used from the Abomination stage on. Its point is room for many mutations.

- **Slots (10):** head, head_2, head_3, torso, wings, wings_2, forelimbs, midlimbs, hindlimbs, tail. The largest body today has 6.
- **Grades:** STR A, DEX C, CON A, INT E, WIS D, CHA F. Scale to be fitted on the ladder so it is the strongest A.
- Mutation parts for the new slot names (midlimbs, and the extra heads and wings) need a pool. Proposal: they draw from the existing head, wings and limb pools.

The Medusa changes category to **Monstrosity** from her stage on: two legs, arms and hands.

## 4. The new stages

Costs and essence follow the existing rungs: C 15 / 30, B 25 / 44, A 40 / 60. Stat requirements are proposals.

### Manticore — C (bird, beast) · new line `manticore`
A four-legged, chicken-headed, winged creature with a barbed tail.
Requires: Lv22, age 3, STR 10, DEX 11, knows Cockatrice Peck. Front row.

| Skill | Kind | Description |
|---|---|---|
| Barbed Tail *(signature)* | active | Hits one enemy for piercing damage based on 1.4x Dexterity. The target takes 3 poison damage a turn for 3 turns. Repeat doses add up. Costs 4 mana. |
| Cinder Spit | active | Hits one enemy for fire damage based on 1.2x Strength. The target burns for 2 damage a turn for 2 turns. Repeat burns add up. Costs 4 mana. |
| Tail Lash | active | Hits all enemies for piercing damage based on 0.6x Dexterity. Each target takes 1 poison damage a turn for 2 turns. Repeat doses add up. Costs 7 mana. |
| Barbed Hide | passive | +6% defence. |

The Chimera now requires: Lv35, age 4, STR 12, DEX 12, knows Barbed Tail (was Stoning Gaze).

### Gorgon — B (bird, beast) · `evil_chicken` line
A six-legged, chicken-headed, winged creature, now too heavy to fly, and all the stronger for it.
Requires: Lv35, age 4, STR 14, CON 12, knows Stoning Gaze. Front row. The Gorgon is raw power: its petrify is the Basilisk's, carried up.

| Skill | Kind | Description |
|---|---|---|
| Stone-Shod Stomp | active | Hits one enemy for bludgeoning damage based on 1.5x Strength. The target is rooted for 2 turns. Costs 5 mana. |
| Trample *(signature)* | active | Hits all enemies for bludgeoning damage based on 0.8x Strength. Each target is staggered for 1 turn. Costs 8 mana. |
| Crushing Beak | active | Hits one enemy for piercing damage based on 1.7x Strength. The target's armour is lowered by 20% for 2 turns. Costs 5 mana. |
| Six-Legged Stance | passive | +8% defence. |
| Great Bulk | passive | +6% strength. |

### Medusa — A (bird, Monstrosity from here) · `evil_chicken` line
A two-legged, humanoid monster with snakes for hair. Her poison and her petrifying gaze far surpass her earlier forms.
Requires: Lv50, age 6, DEX 16, WIS 14, knows Trample. Back row (her damage comes from gazes and venom).

| Skill | Kind | Description |
|---|---|---|
| Gaze of Stone *(signature)* | active | Hits two enemies with a psychic hex. Each target is petrified for 2 turns. Costs 10 mana. |
| Serpent Hair | active | Hits all enemies for poison damage based on 0.9x Dexterity. Each target takes 3 poison damage a turn for 3 turns. Repeat doses add up. Costs 10 mana. |
| Venom Kiss | active | Hits one enemy for piercing damage based on 2x Dexterity. The target takes 4 poison damage a turn for 3 turns. Repeat doses add up. Costs 6 mana. |
| Petrifying Glance | active | Hits three enemies with a psychic hex. Each target is petrified for 1 turn. Costs 12 mana. |
| Medusa's Regard *(level 100)* | active | Hits all enemies with a psychic hex. Each target is petrified for 1 turn. Costs 18 mana. |
| Deceptive Grace | passive | +8% dodge. |
| Serpent's Blood | passive | +6% crit chance. |

### Abomination — A, the strongest A (bird, new Abomination body) · `manticore` line
A many-legged, many-winged, many-headed monstrosity: huge, and the most frightening thing met so far.
Requires: see section 2 (two roads). Back row (it breathes).

| Skill | Kind | Description |
|---|---|---|
| Fivefold Breath *(signature)* | active | Hits all enemies for fire damage based on 1x Strength. Each target burns for 3 damage a turn for 2 turns and takes 2 poison damage a turn for 2 turns. Repeat burns and doses add up. Costs 12 mana. |
| Dreadful Chorus | active | Hits all enemies for force damage based on 0.8x Strength. Each target is afraid for 2 turns. Costs 9 mana. |
| Wingstorm | active | Hits all enemies for bludgeoning damage based on 0.8x Dexterity. Each target is staggered for 1 turn. Costs 8 mana. |
| Many Maws | active | Hits one enemy for piercing damage based on 2.2x Strength. The target bleeds for 4 damage a turn for 3 turns. Costs 6 mana. |
| Many Bodies | passive | +10% hit points. |
| Endless Hunger | passive | The first time hit points fall to 50%, this fighter gains 8 hit points back each turn for 4 turns. Once a fight. |

### Basilisk — C (changed)
Stoning Gaze becomes the line's first petrify, single target: *Hits one enemy with a psychic hex. The target is petrified for 1 turn. Costs 7 mana.* (was: all enemies, rooted for 1 turn). The Cockatrice's Petrifying Gaze stays "rooted".

## 5. Where they live

| Stage | Wild | Dungeons |
|---|---|---|
| Manticore | yes, rating C (hills and badlands) | room monster in a new `manticore_den` theme (C) |
| Gorgon | yes, rating B | room monster in `manticore_den` and a new `gorgon_hold` theme (B) |
| Medusa | no (dungeon only) | boss of `gorgon_hold`, built from her stage |
| Abomination | no (dungeon only) | boss of a new A theme, `the_hatchery` (rooms: Chimera, Gorgon, Basilisk) |
| Chimera | as today | the cockatrice roost's boss is built from the Chimera stage instead of a fixed stat block |

## 6. Decided (Daryl, 2026-12-31)

1. Petrify: single target on the Basilisk; the Medusa's gazes hit several, and her level-100 skill petrifies the whole board.
2. Families: the Basilisk, Gorgon and Medusa count as both bird and serpent (mutation pools and dungeon themes). The Manticore, Chimera and Abomination stay bird.
3. The Abomination has the 10 slots above.
4. The Medusa and the Abomination are dungeon-only for now.

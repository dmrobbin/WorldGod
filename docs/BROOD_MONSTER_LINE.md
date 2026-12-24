# Brood monster line: Marrow brood (for review)

Status: draft in `content_staging/monsters.yaml`. Not yet in the live content. Each stage carries a rating from F (weakest) to A
(strongest). The ratings will be the basis for matching monsters to dungeon spawns when the dungeon work is reworked.

## The idea

A brood creature starts as a larva and grows by eating (bio-mass, see MONSTER_DESIGN.md). Each stage asks for a little more
than the last: a level, a stat, a skill from the stage before, and some cycles at the previous stage so it cannot be rushed.
Each stage gains a skill that changes how it fights, and the growth stats make it harder to kill.

The line is built the way the classes are: a clear identity at each step, skills that build on the ones before, and an
active skill that fits the job the stage does in a fight.

## Stages

Every stage label of the four brood lines starts with "Brood " (N1, 2026-12-23): "Brood Larva", "Brood Drone", "Brood Queen's guard", "Brood Web Drone", "Brood Rockjaw" and so on, because a bare "Larva" says nothing. Ids are unchanged; the table below is by label.

| Stage | Rating | Bio-mass cost | Requires | Essence | Growth | Skills |
|---|---|---|---|---|---|---|
| Brood Larva | F | 0 | (the start) | 6 | none | Brood Bite (2 mana, bleeds) |
| Brood Drone | E | 0 | level 2, STR above 5, 2 cycles as a larva | 12 | STR +3 | Hard Shell (+5% defence), Lash (2 mana, bleeds) |
| Brood Warrior | D | 3 | level 4, STR above 8, Hard Shell, 3 cycles | 18 | STR +4, CON +3 | Chitin Plates (+7% defence), Brood Crush (3 mana) |
| Brood Spitter | C | 10 | level 7, CON above 10, Chitin Plates, 3 cycles | 26 | CON +4 | Thick Ichor (+5% ward), Venom Spit (9 mana, poisons three turns) |
| Brood Guardian | B | 20 | level 11, STR above 14, CON above 13, Venom Spit, 4 cycles | 36 | STR +5, CON +5 | Carapace (+12% defence), Brood Slam (4 mana, stuns two turns) |
| Brood Queen's guard | A | 40 | level 16, CON above 18, STR above 16, Brood Slam, 5 cycles | 60 | CON +6, STR +6, INT +4 | Brood Mind (+8% strength), Swarm Sweep (2 mana, strikes every foe) |

## How the ratings are meant to work

- **F** is what a dungeon of the lowest rank can hold: a larva, which dies to most parties.
- **A** is the guard of the brood's queen: the strongest thing the line makes, and only a strong, high-rank party should meet it.
- The rating is a property of the stage, not of the creature. A larva that evolves is no longer F.

## Points to check before this goes live

1. **Costs and ages.** The bio-mass costs (0, 3, 8, 15, 25, 45) and the cycles at each stage are first guesses. They should
   be checked against how much food the brood actually eats (`economy._feed_brood`), so that a guardian is possible in a
   normal run but not a common one.
2. **The active skills are reused abilities**: quick_knife, raid_cut, power_strike, venomous_hex, crushing_shove and
   scythe_swing. None of them is a new ability, so the engine needs no new work for these.
3. **Venom Spit uses the poison type** (venomous_hex). It is the only poison attack in the line; the Spitter is the
   brood's ranged-feel stage.
4. **Status effects.** Brood Slam stuns, and Venom Spit poisons. Neither uses blind, fear or taunt, so the open status
   question does not affect this line.
5. **Engine gap.** Monster skills carry a `monster` key instead of a `class` or `family`. The content validator
   (`content.py`, the skill ownership check) does not yet accept that key, so it reports each monster skill as having no
   owner. The content itself is otherwise clean. This needs Yanagi's change before the line can load.

## Branches from the larva (added for review)

A larva does not have to become a drone. Its stage lists `branches`, the first stage of each line it may become:

| Branch | Line | Entry stage | Theme |
|---|---|---|---|
| Marrow | marrow_brood | Brood Drone | the guard line above: defence, crushing blows, then the queen's guard |
| Spinner | spinner_brood | Brood Web Drone | binds and weakens the foe; poison from the Venom Weaver; the Web Matriarch is the apex |
| Stalker | stalker_brood | Brood Nymph | quick and quiet; bleeds, pounces and marks; the Reaper is the apex |
| Burrower | burrower_brood | Brood Burrow Grub | heavy and armoured; shoves and stuns; the Rockjaw is the apex |

Each branch runs four stages, rated E, D, C and B, with the same cost curve as the marrow line (3, 10 and 20 bio-mass).
The queen's guard (A) is the only A stage, and it stays on the marrow line.

Entry stages cost nothing (the first stage of a line always costs nothing), so the choice of branch is about stats, not
bio-mass. The marrow drone's cost is now 0 as well, so every way out of the larva starts free.

**Engine change needed (Yanagi).** Lines are linear today: `next_stage` only looks at the next stage of the same line. A
larva with `branches` needs the engine to pick one branch when it evolves, by the requirements each branch entry meets,
and to move the monster onto that branch's line. Until that is built, the larva evolves into its own drone as before.

## Bio-mass pacing (decided, for review)

The first real stage is free, and the costs climb after that: 3 for the second stage, 10 for the third and 20 for the
fourth. The A stage costs 40. A brood creature gains about one bio-mass per cycle it is fed, so a fourth stage takes
roughly 20 cycles of feeding, and the queen's guard about 40. Level and skill requirements still gate each stage, so
the monster has to fight to gain levels and learn its skills, and to feed, before it can move on. Decided by the user: the marrow drone costs 0, the recommended option.

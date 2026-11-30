# Monster design

Status: the bones are built. Lines and stages are data (`content/monsters.yaml`), and the file is empty until lines are
designed. Read with `PROJECT_REFERENCE.md` and `COMBAT_DESIGN.md`.

## What a monster is

A monster belongs to a **line** and is at one of its **stages**. It does not have a class, a caste, or a family. Its
power comes from its stage, its essence, and the skills the stage teaches.

- **Bio-mass** is stored. Each cycle the brood eats, every monster on a line gains `monsters.biomass_per_food` for each
  unit eaten (`economy._feed_brood`). It does not decay.
- **Evolution** moves a monster to the next stage once everything in the stage's `requires` is met, and it spends the
  stage's `cost` in bio-mass. Evolution runs once a cycle (`monsters.evolve_monsters`).
- **Essence** is the monster's mana. The stage sets the pool (`essence`), so a monster's power grows with its stage.
- **Skills.** A stage teaches its `skills`. They are merged into the skill table with `monster` and `stage` keys, so
  abilities and passives work through the same fight engine as people's skills.

## The stage format (content/monsters.yaml)

```yaml
lines:
  ash_brood:
    label: Ash brood
    description: ...
    stages:
      - id: larva                # the first stage is where a hatchling starts
        label: Larva
        cost: 0                  # bio-mass to reach the stage; the first costs nothing
        essence: 6               # the pool at this stage
        skills:
          - id: nip
            label: Nip
            kind: active
            ability: power_strike   # an ability from abilities.yaml
            mp: 2
            gear: any
            description: A quick bite.
      - id: drone
        label: Drone
        cost: 3
        requires:
          level: 2               # level the monster must have
          stats: {STR: 5}        # stats strictly above these
          skills: [nip]          # skills it must already know
          age: 2                 # cycles at the previous stage, so it cannot be rushed
        essence: 12
        growth: {STR: 3}         # added to the stat once, when the stage is reached
        skills:
          - id: hard_shell
            label: Hard Shell
            kind: passive
            effect: {defence: 0.1}
            gear: any
            description: A hard shell that turns blows.
```

`python simulate.py designer` writes the same shape. Its Monster line tab builds the stages, and its Skill tab (owner:
a monster line, then the stage) drafts each stage's skills. The export nests each stage's skills under the stage.

## Rules the code checks

`monsters.problems` (run by `validate_content`) reports:

- stage ids repeat, or a line has no stages
- the first stage costs bio-mass
- a stat, a required skill, an ability, or an effect key does not exist
- a skill is neither passive nor active

## Where it plugs in

| Piece | Where |
|---|---|
| Data and checks | `content/monsters.yaml`, `src/worldgod/monsters.py` |
| Bio-mass from food | `economy._feed_brood`, after the brood's upkeep is taken |
| Evolution | `cycle.run_cycle`, after food is produced and eaten |
| Essence | `mana.max_mana`, which reads the stage's essence |
| Joining a line | `brood.new_hatchling`, when `monsters.default_line` is set |
| Skills | merged into `content.skills` at load, so `combat` and `skills` need no change |

## Deliberately left for later

- More than one line. The code takes a line id everywhere, so lines can be added without changing the engine.
- Kills and other experience as requirements. The first version uses level, stats, skills and age.
- Monsters in the realm's population, food and power accounting beyond the brood's upkeep.
- Player control of a monster. Monsters choose their actions in fights, as people do.

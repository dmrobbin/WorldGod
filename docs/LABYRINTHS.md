# Labyrinths: the Depths, and a monster that is a player's character

Status: **design approved by Daryl on 2026-12-22 (answers: full list, recommended, unlimited, recommended). L1 and L2 built and committed (`81a1989`); L3 committed (`3ea0d16`); L4 built (uncommitted). All four steps are built.**
Builds on `docs/MONSTERS_G12.md` (the monster lines, T6 skills, T7 and T7b body parts, section 3.12 the Proving Halls).

**Word.** A multi-floor, chained dungeon is a **labyrinth** (Daryl, 2026-12-22). There are two: **the Depths** (this document: where a player monster begins) and **the Proving
Halls** (MONSTERS_G12.md 3.12, T14: twelve floors in the capital for levelling and testing). They share the maker of floors (L1 below) and nothing else.

## 1. The design

### 1.1 Create a monster

Character creation gets a second tab beside the human one: **Create a monster**. The player picks any level 1 base stage, which is any of the 7 lines whose first stage is rated F
(`monster_player.starting_lines`): the marrow brood **Brood Larva**, **Spirit** (undead), **Ant larva**, **Blue slime**, the serpent **Hatchling**, **Kitten**, **Spark**. Each card shows
the stage's skills, its body slots, the parts the line can come to grow (grouped by slot, hover for what a part does, exclusive parts marked), and where the line leads (the class tree
widget, read as an evolution tree). Then a name, then the Depths. A monster begins at level 1 on no side (`faction: None`, so the brood's logic never counts it), with no purse, and is
controlled by its player like any character.

### 1.2 The Depths

- **Six floors: F, E, D, C, B and A** (four until 2026-12-31: see the log). Each floor holds a repeatable dungeon of that rank filled with the line monsters of that rank, **no chests**. The theme is rolled per day. Rooms
  cleared stay cleared until the next day, then the whole floor refills (a new layout). The player may leave mid-run to the floor's rest area at any time.
- **A rest area on each floor** (a small placeholder place): go into the floor's dungeon, rest, evolve (when ready), challenge the warden.
- **The warden** is the strongest stage of the floor's rank (a config list per rank, defaulting to the strongest by power), at the top level of the rank, with its exclusive parts. The rest
  area shows the warden's stage and level before the player commits. **Attempts are unlimited.** A loss is **death**, as in any fight. A win opens the next floor's rest area. Beating
  the C warden ends the Depths: an "emerging to the surface" placeholder screen, a save, and surface play comes later.
- **Death in the Depths** follows the same fall rules as a human character (`fall.py`).
- **The world** runs on above. No CPU ever sees the Depths: they are not in `world.dungeons`, have no mouth on the map, and a world with no monster player never makes them, so the
  non-player digests do not move.

### 1.3 The menus

A monster keeps every menu a human character has, except: **Class becomes Species** (the line, the stage, the rank, the categories, how its stats grow, the evolution tree with each
requirement's progress, the stage's skills) and **Equipment becomes Mutations** (the body's slots, the grafts, the part in each slot and what it does). The places a human uses
(guild desk, shops, travel, recruiting a party) are hidden while a monster is underground.

### 1.4 Evolving (L4)

When any branch's requirements are met the Main screen shows an **Evolve** action. The player picks a branch if there is more than one, then picks the 3 parts from the **full list** of
what the stage can grow (Daryl chose the full list over random offers): at most one general part, the tier cap, grafts and exclusive parts as T7b. Confirm: one day passes (the
player sleeps), then a wake-up report shows the new stage, stats, skills and parts.

## 2. Build order

| Step | What | State |
|---|---|---|
| **L1** | Line-monster rooms: a theme's `room_monsters` and `boss` name `line/stage` (or `line/stage@level`); the room carries `line`, `stage`, `level`; the foe is built as a hunt builds one. Shared with the Proving Halls (T14a) | built |
| **L2** | The monster player: the creation tab and cards, `make_monster`, the Species, Mutations and Skills windows, the monster's short menu, the world leaving it alone, a seated fight driving its actives | built |
| **L3** | The Depths: four floors, the rest areas, the daily refill and theme roll, the wardens, the emergence stub, the fall; which places a monster sees | built |
| **L4** | The Evolve action, the part choice, the day's sleep and wake-up report; save format 11 for the Depths' state (old saves load) | built (section 4b) |
| **L5a** | Rest until the floors refill | built (section 4c) |
| **L5b** | Walk back to any floor reached; a hunt of one foe from the rest area | built (section 4d) |
| **XP-up** | A kill pays more for a foe above the player (players only); a foe shows its monster line | built (section 4e) |
| **E1** | The monster pack: up to four creatures (by rating) that fight beside the monster, share what it wins, grow by the computer's rules and die for good | built (section 4f) |
| **E2** | Hunt becomes Explore: a draw of seventeen results, some of which recruit, carry an effect or hold an egg | built (section 4f, E2) |
| **F1** | Fleeing in mapped dungeons: a player's Retreat in any unsealed room, with a speed-based chance; a flight on a map falls back a room | built (section 4g) |

## 3. L1: line-monster rooms (built)

- **Syntax** (`content/dungeons.yaml`, new top-level `labyrinth_themes`, never drawn by a god and never in a world's dungeons): `room_monsters: ["marrow_brood/larva", "blue_slime/blue_slime", "marrow_brood/drone@9"]`;
  `boss: {label, line, stage, level}`; `rank` is the floor's rank; `boss_adds` may name line entries too. `content.validate_content` refuses a labyrinth theme without a rank, without room
  monsters or a line boss, or naming a line or stage that does not exist.
- **The room** (`model.Room`): new fields `line`, `stage`, `level` (an old save reads them as `""` and 0 through the class defaults; every reader uses `getattr`). Its `hp`, `attack`,
  `armour` and `speed` are what the creature has (`wild._template`), so `foe_scale` (several foes to a room, each weaker) works unchanged. Its `xp` is `wild.stage_xp` (the share of
  a level's cost a hunt pays, times the rating's multiplier) and its `loot` the stage's wild entry's drops by rating (`wild.stage_drops`). The room is **not** made stronger by the dungeon's
  strength or ramp: its level is its strength. A boss that is a line stage draws no mutations: it has its stages' parts already.
- **The level** of a line entry is the entry's `@level`, else `generate(..., foe_level=...)`, else the stage's own level (1 for a stage that asks none).
- **The fight** (`combat.combatant_of_monster`): a room with a `line` is built by `wild.combatant_of_stage` (stats, skills, passives, armour, mana, body parts and `marks`), then
  its hit points, blow and abilities are scaled to what the room holds (a room of several foes). Each foe is its own copy.
- **The XP tier rule** (`xp.tier_rule`, off): a line foe is paid by its stage's own tier and level, not the dungeon's rank.
- `generate(content, theme_id, spend, seed, dungeon_id, god, created, foe_level)`; `dungeon.theme_of`, `line_entry`, `stage_rating`, `is_line_entry`. An ordinary theme builds the same dungeon as before.
- Tests: `tests/test_labyrinth_rooms.py` (20).

## 4. L2: the monster player (built)

- `monster_player.py`: `starting_lines`, `cards` (also inside `creation.starting_cards`, key `monsters`), `make_monster`, `tree_for`, `parts_of_line`, `species_view`,
  `mutations_view`, `skills_view`, `allowed_actions`, `level_floor`, `missing`, `needs_of`.
- `session.create_character(player, {"name", "monster": "<line id>"})`; `GET /api/player/options` carries the monster cards; `GET /api/player/species` and `/api/player/mutations` are
  menu views; the Skills window (`/api/player/tree`) returns the stage skills in the class tree's own shape (each stage a cluster: learned, available at a level, or locked behind the
  next stage). The state's `character` has `kind` (`monster` or `human`) and, for a monster, `species`; `numbers.species`.
- **The menu.** A player's monster's action list is config `monsters.player.actions` (rest in the open, read lore); sleeping rows come from `sleeping.menu_rows`, as for anyone. The journal
  gives it no guild goals. The Party tab and the More sheet's Travel entry are hidden while the character is a monster.
- **The world leaves it alone.** `monsters.evolve_monsters` skips any controlled person; `monsters.refresh_name` keeps the name its player gave. A monster's `faction` is `None`.
- **The ladder's level.** The content gives a branch's first stage no level (a red slime asks nothing of a blue one), which a CPU takes as it comes. A player's monster must have the level
  of the rating's rung (config `monsters.player.rank_levels`: E 5, D 12, C 22, B 35, A 50) before the Species window calls a path ready (`level_floor`, `missing`). L4 uses the same gate.
- **The UI** (`player/`): the creation page has two tabs (Create a character, Create a monster) with the species cards beside their evolution trees (`WG.classTree` with `words` and
  `tiers` options, so the tree reads "First stage" and "Your stage now"); `screen_species.js` and `screen_mutations.js` are the two windows; the Status slot's tabs are Status, Species,
  Mutations and Skills for a monster; the header, vitals, Main status and sheet say Species where they said Class; the Main screen's gear card is the Mutations card.
- Tests: `tests/test_monster_player.py` (34).

### 4.1 Does player combat already drive a monster's actives? Yes.

Checked by test (`test_player_combat_drives_a_monsters_signature_summon_and_phase`): a controlled marrow brood queen's guard with a seat that answers each turn. `combatant_of_person`
already builds `abilities` from a person's skills (a monster stage's skills are merged into `content.skills`) and `phases` from its skills; `seated_controllers` hands the seat that
list; the seat is offered the signature active (`brood_swarm_sweep`) and the summon (`call_the_brood`) with their targets and whether each is usable; choosing the summon called two
drones to the player's side (they act under the CPU), and the half-health phase fired ("shrieks, and the swarm quickens"). Nothing had to be built. What the page shows for a monster
(the combat screen's ability list, the line-up marks for its body parts) is the same as for a person.

## 4a. L3: the Depths (built)

**State.** `NPC.depths` (a dict; empty for everyone else) is the whole record: `{floor 0..3, day, cleared [room numbers], floor_cleared, wardens ["F", ...], emerged, told, woke_told, saved}`. It is
pickled with the person, so **no save format bump** (an old save reads it as empty; L4 may still want format 11 for the evolve state). A floor is never stored: it is made again from
(world seed, day, rank) and kept in a module cache. A monster with a record is in **no place of the world**: `locations.place_index` and `site_index` skip it, `note_met` skips it, no
journal goal, dungeon list, menu row or CPU ever sees it, and there is no `Dungeon` in `world.dungeons` for the Depths. A world with no monster player makes none of this (the digests hold).

**Floors** (`content/config.yaml` `depths`, `content/dungeons.yaml` `labyrinth_themes`). Four floors F, E, D, C, each `{strength, foe_level, pace, warden_level, warden}`; 18 themes
(F 4, E 5, D 5, C 4) drawn from the lines that have stages of the rank. Each day's theme is `Random(f"{seed}:depths:{day}:{rank}").choice(themes of the rank)`; the layout is
`dungeon.generate(...)` at the floor's strength and foe level with every coin, hoard and treasury stripped (treasure rooms read "an empty chamber/vault"). `pace` scales the floor foes' hit
points and blows (the F floor is 0.4, see the survival table in section 5.2). The day turns at 00:00: the cleared rooms are forgotten and a new floor (new theme, new layout) stands. `biomass_per_kill`
F 0.5, E 1, D 2, C 3 is paid for each foe beaten, by the foe's rating.

**A run** is an instance, as a human's is: `session.queue_depths(player, "floor" | "warden")` queues an enter intent; `cycle._enter` calls `depths.enter`, which makes a **one-member party**
(solo: no `form_party`; summons still join as allies in the fight), `instance.send(kind="depths")` keeps the monster away for the run's beats (`dungeons.time`, 3 beats a room), and
`instance.come_back` calls `depths.finish_run`, which plays `expedition.run` with a `labyrinth` policy: no rank refusal, no chests, no coin or treasure, no collapse, no clears or
promotion, no world event; rooms already cleared today are walked through; **the monster may retreat to the rest area from any room that is not sealed** and the rooms it cleared stay
cleared (re-entering the same day goes to the same partly cleared floor); camp rooms heal fully; a lost fight is a fall by the human rules (`fall.py`: the wheel, one chance in three). Bio-mass
and experience are paid at once (`_grant_xp(only=...)`), the run summary shows "Bio-mass", and nothing is carried out (no pack).

**The wardens.** One sealed room (no retreat), the warden alone. The stage is `warden: "line/stage"` in the config or, by default, the stage of the rank with the most hit points times blow at
the warden's level; the level is one below the next rank's rung of the ladder: F Spirit (level 4), E Zombie (11), D Skeleton Knight (21), C Juvenile Queen (34). The rest area shows the stage,
its rank and its level before the player commits ("Face it / Not yet"). **Attempts are unlimited**; a loss is a fall, a win opens the next floor's rest area (`floor + 1`, the day's rooms fresh).
Beating the C warden sets `emerged`: the screen says the monster comes out into the light (config `depths.text.emerge`), the game is **autosaved once** ("when you came out of the Depths"), and
"Go on" marks it told. The surface itself is not built, so the monster stays nominally in the capital (invisible while `emerged` is false; after that the world sees it again).

**The rest area** (`#view-depths`, the Main screen of a monster below; screen_depths.js): where-bar of the four floors, the System's waking words (until the first descent), the floor's text,
today's floor (theme, foes' level, rooms cleared, the time a run takes, the refill clock), the warden preview, rest (an hour: a quarter of hit points and mana, as the inn rate; or **Sleep here
until 06:00**, free, a full heal and the refill when the day turns), the Evolve card (shows the need or "ready"; the button is a disabled placeholder until L4) and the Mutations card. The
menu is the monster's short one: no guild, inn, shops or travel, and the Journal goals are the Depths' (hurt: rest; floor not done: go down; else the warden).

**UI fixes.** The Species page and the tree say "N min / h / days at this stage" in the clock's units (`monster_player.time_text`), never "cycles"; the monster tree's epic buttons read "Show N more".

**Files.** `depths.py` (new), `player/screen_depths.js` (new); `model.py`, `expedition.py`, `instance.py`, `cycle.py`, `locations.py`, `sleeping.py`, `session.py`, `studio.py`, `journal.py`,
`runsummary.py`, `monster_player.py`, `content.py` (validation), `content/config.yaml`, `content/dungeons.yaml`; the page: `index.html`, `core.js`, `shell.js`, `screen_location.js`,
`screen_class_tree.js`, `screen_species.js`, `screen_mutations.js`, `screen_dungeons.js`, `screen_combat.js`, `player.css`. Tests: `tests/test_depths.py` (27).

## 4b. L4: Evolve (built)

**Flow** (`screen_depths.js`, the `#depthsFlow` window on the Depths' main view). The rest area's **Evolve** card is live when any branch's requirements are met (disabled with the reason
otherwise), and the journal's first goal becomes "Evolve". Then: (1) **Path**: one card per branch that is ready (the stage's skills, how it grows, a "Body" note when slots open, close,
move or are left without a slot); skipped when only one path. (2) **Three part picks**, each showing the **full list** of what the new stage may grow, grouped by slot, each with its tier,
effect and marks (General, Exclusive, Graft, Improves X, Replaces X). The rules are the engine's: at most one general part per evolution, the tier cap, a filled slot is not offered, a graft
takes no slot (T7b), an exclusive part only for its stage; a **later pick sees what earlier picks opened or filled** (twin heads opens a second head slot for pick 2). A side list "Your picks"
has **Change** on each pick; **Back** steps back; **Not now** leaves with nothing changed. (3) **Summary**: stage and rank, stat changes, the three parts, the skills gained and lost, slots
opened and closed, then "Evolve and sleep through the day". (4) The bed is made; the **wake-up report** (goddess voice, never "it") shows the new stage and rank, stat changes, hit points and
mana before and after, the parts grown, skills gained and lost, the body's new slots. "Go on" tells the server it was read (`/api/player/evolve/told`) and it is not shown again.

**The engine does the work** (no forked rules). `monster_player.evolution_plan(world, content, person, to, picks)` is stateless: it runs the engine's steps on a deepcopy of the monster
with a small `_Sim` world (seed, settings, events) and the pick list answering `mutation_chooser`, so the options it offers per pick are exactly `monsters.part_options` after the earlier
picks. `evolve_now` applies the same steps to the real person: `monsters.evolve` (next stage in the same line: spends bio-mass, `evolutions += 1`, adds the stage's growth) or
`monsters.branch` (a stage of another line), then `monsters.grow_mutation` three times with `settings["mutation_chooser"]` set to the player's picks (and removed afterwards, also on an
exception), then `refresh_slots` and the passives. A pick that is not in the list, too many or too few picks, or a path not ready is refused with nothing changed.

**Atomic at bedtime.** Nothing is applied while choosing. Confirming queues `sleep` at `depths` with `payload={"at":"depths","evolve":{"to","picks"}}` (logged, so a replay does the same);
`cycle._sleep` passes it to `sleeping.go_to_bed`, which validates (`evolution_refusal`), calls `evolve_now`, and sleeps `day_beats` (240 beats): `asleep_until`, and
`person.depths["evolving_until"]`; `wake_early` refuses until then ("you are changing: the day is not over"); `wake_due` heals fully. The floors refill as the day turns (they are regenerated from seed, day and
rank), and the report is stored in `person.depths["report"]` (`report_told` false) until the page marks it read. Only at the Depths' rest areas, never below or in an inn.

**Branch into another line** (blue slime to red, green or yellow slime; a larva to drone, web drone, nymph, burrow grub; spirit to zombie or skeleton): `monsters.branch` changes the line, species,
tree and Species window; parts keep, slots re-derive (`refresh_slots`: a part in a slot the new body lacks moves where the content says, e.g. an ooze's left hand "Left claw" becomes "Membrane", or
stays as a **stray**: it still works in a fight, and the Mutations window lists it under "Parts with no slot"). A branch gives **no stat growth and no `evolutions` count** (the engine's rule, kept; see flag 9).

**Save format 11.** Yes, bumped: an old world's carried content has no `config.depths`, no `dungeons.labyrinth_themes`, no `config.monsters.player`, and its pickled people have no `depths`
attribute (a dataclass `default_factory` leaves no class attribute). `saves._adopt_depths` (step from 10) gives every person `depths = {}`, fills the three missing sections (deep, never
overwriting) from the current content, and applies the frost-to-ice rewrite once more (the T7 part `frost_mist` is now `ice_mist`, "Ice mist"). The evolve state itself lives in the `depths`
dict (no other storage). A format 10 save loads and plays (tested), and an evolving monster survives a save and load.

**Small fixes.** `monsters.mutation_words(spec, own=True)` said "the foe" instead of "you" for a part the player picks or owns; since D1 one text serves both readers ("the target", "the attacker") and `own` is kept
only so the old callers still work. The F warden card's "the e floor opens" is fixed (done in L3): `leads_to.replace(/^The /, 'the ')` gives "the E floor opens".

**Files.** `monster_player.py` (evolution_plan, evolution_refusal, evolve_now, part_option, strays), `sleeping.py`, `cycle.py`, `session.py` (`queue_sleep(evolve=)`, `evolve_plan`, `evolve_told`),
`studio.py` (`/api/player/evolve/plan`, `/told`, sleep forwards `evolve`), `depths.py` (the evolve view, goal), `monsters.py` (`mutation_words`), `saves.py` (format 11), `content/config.yaml`
(`depths.text.evolve`, `evolved`), `content/mutations.yaml` (`ice_mist`), the page (`index.html`, `screen_depths.js`, `screen_location.js` `WG.sleepAt(at, extra)`, `screen_mutations.js`, `player.css`).
Tests: `tests/test_evolve.py` (25).

**Measured: evolving at level 5 and going on to the D rest area** (scripted monster, `play2.py` in the build's scratch: clear the F floor daily, evolve at level 5 taking the first listed
options, face a warden at warden level + margin, otherwise clear the floor, otherwise sleep; prefers a usable damage ability; 3 seeds per line, 21 monsters per margin; the F warden is a
level 4 Spirit, E a level 11 Zombie, D a level 21 Skeleton Knight). Margin 1 (warden at level 5/12/22) and margin 2 (6/13/23):

| | reached E rest area | reached D rest area | evolved at 5 |
|---|---|---|---|
| margin 1 | 11 of 21 | 5 of 21 | 9 |
| margin 2 | 15 of 21 | 4 of 21 | 9 |

By line at margin 1 (E / D of 3): ant larva 3 / 1, blue slime 0 / 0, cat 2 / 0, elemental 1 / 0, marrow brood 2 / 2, serpent 1 / 0, undead spirit 2 / 2. At margin 2: ant 3 / 1, blue 2 / 0, cat 3 / 0,
elemental 0 / 0, marrow 2 / 1, serpent 3 / 0, undead 2 / 2. A survivor reached the D rest area on **day 7 to 9 at level 12 to 14** (evolving at level 5 on day 3, and a second evolution at level 12 for the
marrow brood and the undead line). **E floor fights** (all monsters that reached E, rooms entered): margin 1, 182 fights, 47% won, 14% wiped (25 wipes); margin 2, 183 fights, 55% won, 13% wiped
(24 wipes); the rest were fights that ended another way (the driver leaving a run). Per line the wipe rate is very uneven: undead spirit 0 of 43 and 0 of 35 (it takes the spirit's evolutions
into a hard zombie), marrow brood 3 of 46 and 2 of 26, ant larva 5 of 40 and 3 of 51, **serpent 7 of 29 and 10 of 42, cat 5 of 14 and 4 of 11, elemental 5 of 10**.
Notes: (a) cat, elemental and serpent have **no evolution at level 5**: their first evolution is a D-rated stage that needs level 12, 8 bio-mass and an age (so they meet E and D as a
level 5 to 11 F-stage body); (b) blue slime's evolution is branch-only (no stat growth), so a level 5 red slime is no stronger than the blue one; it lost the F warden at level 5 twice in
each of two seeds; (c) deaths on day 0 (a seed of most lines) are the level 1 monster losing the first fights. The driver is cruder than a player.

## 4c. L5a: rest until the floors refill (built)

**The button.** The rest area's Rest panel has a third button beside "Rest an hour" and "Sleep here until 06:00": **"Rest 7 h 20 min until the floors refill (00:00)"**. The time is what is left to the next
day boundary (`depths.next_refill`, the 00:00 the floors refill at), as the game's own duration label gives it (at the start of a day it reads "Rest 24 h ..."). The three buttons are stacked full width.

**The rule I chose** (`depths.refill_rest_refusal`): it is enabled when the floor has **something cleared today** (a room cleared, or the floor finished), because that is what there is to wait for. It is disabled
with **"Today's floor is still fresh."** when nothing is cleared, and **exactly at refill time** (a new day has already refilled the floor, so it is fresh): the check compares the monster's recorded day with the
day of the beat the rest would start. It is also refused with the usual reasons when the monster is asleep ("you are asleep"), busy, fallen, or not in the Depths. A fresh-floor monster that wants the night anyway
still has "Sleep here until 06:00". It is not offered while evolving (the evolve flow sleeps a whole day by itself) and the server refuses the two together.

**What it does.** A **rest, not a sleep**: `depths.rest_until_refill` holds the monster as a rest activity (`activities.begin`, kind `rest`, the same as the rest area's "Rest an hour") for exactly the beats to the
boundary, and gives back the rest rules' share for every hour in that span: `rest_hour` heal and mana (a quarter an hour) times the hours, never past full (`healing.heal` caps it). So a rest that ends in 2 hours
gives back half, a rest of 4 hours or more gives back everything, and sleeping still gives back everything whenever it is taken. Hurt people also recover a little each cycle anyway (`combat.recover_wounds`), on top.
The monster gets up at **00:00 exactly** (the activity's end is the boundary beat), the floors are the new day's (regenerated from seed, day and rank), nothing is cleared, the page lands in the rest area with the new
floor's theme and run time shown, and the button is disabled again ("Today's floor is still fresh.").

**A logged intent.** It is the `sleep` intent with `payload={"at": "depths", "rest_until": "refill"}` (`session.queue_sleep(player, "depths", rest_until="refill")`, `/api/player/sleep` forwards `rest_until`,
`cycle._sleep` passes it to `sleeping.go_to_bed`, which validates again at the beat and starts the rest). It is checked when queued (refused before any time passes, with the reason) and again when the beat runs; an
autosave "before you rested" is made as for a bed. Replaying the same intent in a fresh world of the same seed lands on the same beat with the same hit points, mana, day and cleared rooms (tested).

**Files.** `depths.py` (`next_refill`, `refill_rest_refusal`, `rest_until_refill`, the view's `actions.rest_refill`), `sleeping.py` (`go_to_bed(rest_until=)`), `cycle.py`, `session.py`, `studio.py`,
`player/screen_depths.js`, `player/screen_location.js` (the "Resting" label), `player/player.css`. Tests: `tests/test_rest_refill.py` (8). No save change (format stays 11): the intent carries its own payload and no
new state is stored.

**Facts for sizing the floors** (measured, nothing changed). Floors made by `dungeon.generate` from the Depths' strengths over 200 days each: `room_count` is `base_rooms 3 + rooms_per_strength 2 x (strength - 1)`, rounded, plus 0 or 1 at random,
capped at `max_rooms 12`; the C floor is a castle and adds its sealed chain on top.

| Floor | strength | rooms (with the start room): min / typical / max | fights (the boss's included): min / typical / max | camps | treasure rooms, traps (mean a floor) |
|---|---|---|---|---|---|
| F | 0.9 | 4 / 4 / 5 | 3 / 3 / 3 | 0 to 1 (typical 0) | 0, 0 |
| E | 1.5 | 5 / 5 / 6 | 3 / 3 / 4 | 1 to 2 (typical 1) | 0.2, 0.1 |
| D | 2.7 | 7 / 7 / 8 | 3 / 4 / 6 | 1 to 2 (typical 1) | 0.6, 0.6 |
| C | 4.0 | 13 / 14 / 14 | 5 / 8 / 11 | 1 to 2 (typical 1.5) | 2.2, 1.0 |

The rooms the Depths counts as "to clear" (`today.rooms`: not the start, camps or treasure) are one fewer on F (3). A full F run is about 36 to 54 minutes of game time (3 beats a room); E, D and C longer.
Treasure and trap rooms appear on E, D and C floors (the Depths takes the coin out, the trap damage stays).

**The map at 20, 30 and 40 rooms** (a scratch copy of the config with `base_rooms` 20/30/40, `rooms_per_strength` 0, `max_rooms` 80, F floor foes at pace 0.05; screenshots at 1280 in
`C:\Users\Daryl\AppData\Local\Temp\to\l3\shots\map_20_1280.png`, `map_30_1280.png`, `map_40_1280.png`, and `map_40_walked_1280.png`). The map screen **copes**: the SVG scales to fit (`WG.dmap.fit`), the header counts "1 of 41
explored", the choice list stays at 3 to 4 rows. What gets worse: **the map is capped near 485 px square**, so at 40 rooms (an 11 by 7 grid) a room is about 38 px and its label ("NOISE", "TRAP", "START", "END ZONE") is
about 5 px high and unreadable; the space either side of the map is unused. At 20 rooms (5 by 7) it reads well; at 30 (9 by 7) the labels are small but legible. Nothing broke: no console errors, every room joins the start.
Cost: `maps.build` 300 layouts of 20/30/40 rooms took 0.31/0.47/0.66 s (about 1 to 2 ms each); a floor regenerates in 8 to 14 ms once warm (the first floor made in a process costs about 2 to 4 s, the same at every size: a
one-time warm-up of the wild templates, not the size); the run summary is about 640 bytes at every size and the expedition record about 0.7 KB a room (12 KB at 17 rooms); the event log grows about 120 events a room
(a 40 room floor is about 5,000 events for 12 rooms entered, mostly the combat log). The Depths' own run time shown to the player (3 beats a room, for the rooms to clear): 4 h 12 min at 20 rooms, 7 h 30 min at 30, 9 h at 40.
**What does break the experience, not the code: a level 1 body cannot clear 20 or more rooms in one run.** The scripted monster, with foes at pace 0.05 and a level-14 label, was wiped after 12 to 20 rooms at every
size (the fights add up with no rest between rooms; a run with trap damage set to 0 was wiped too, at room 15 of 41): fight and trap counts scale with the room count, so a bigger floor needs a retreat-and-rest rhythm (a labyrinth's party may already leave
from any room that is not sealed, and L5a makes the wait for the refill one click) or fewer traps per room, and the day's rest needs the refill rest above.

## 4d. L5b: back down to a floor already reached, and a hunt from the rest area (built)

Both came from Daryl's playtest: he beat the F warden just barely, landed in the E rest area too weak to win anything on that floor, and had no way back down (a soft lock). The rest area now has
**a floor bar you can walk**, and a **Hunt** button.

**The floor bar** (the where-bar at the top of the Depths screen, `drawWhere` in `screen_depths.js`). Each of F, E, D and C is one of: **"you are here"** (highlighted), **"reached"** (a button, with its walk time: "E reached
30 min walk"), **"warden beaten"** (the same button, on a floor whose warden fell) or **"locked"** (dashed and dimmed: a floor deeper than the furthest the monster has stood on; not clickable, and the server refuses it with
"you have not reached the E floor"). A click walks to that rest area. The goal bar and the Main page follow whichever floor the monster is on (`rank_of` reads the current floor), so the F rest area after a walk back is the F
rest area in every card: its theme, its cleared rooms, its warden card (see below) and its hunt.

**The walk.** `depths.start_walk` holds the monster as an activity (`activities.begin`, kind `depths_walk`) for `walk_minutes` (config `depths.walk_minutes`, **30**, 5 beats at 6 minutes a beat) for **each floor
between**: F to E is 30 minutes, F to D is an hour. Nothing else happens on the way (no foes, no refill: the clock simply runs and a refill at 00:00 on the way applies on arrival, since the floor you land on is read for the
day you arrive). It lands in the target's rest area, hurt as it left. It is refused (with the reason shown on the button's chip) when the target is the current floor ("you are on the E floor"), a locked floor ("you have not reached the D floor"), or the monster is asleep, away, busy or fallen (`_busy`).
The walk is queued as the same `enter` intent as a run, with payload `{"depths": "travel", "to": "F"}` (`session.queue_depths(player, "travel", to="F")`), so it is logged and replays.

**What a floor remembers.** `person.depths` keeps the **current floor** (`floor`, `day`, `cleared`, `floor_cleared`, as before) and the **furthest floor reached** (`deepest`), plus `stash`: for each floor
left today, `{day, cleared, floor_cleared}`. Walking away stashes the floor you stood on; walking in restores its stash when it is from the same day (the rooms you cleared are still cleared, "0 of 3 rooms" reads
right) and starts it fresh when it is from an earlier day (the daily refill has been through it). Stale stashes are pruned. `deepest_of(state)` is `max(deepest, floor)`, computed **before** the floor is changed.
**No save format bump** (stays 11): an old format 11 save has no `deepest` or `stash` and loads with current floor = furthest, walks fine and keeps its furthest floor when it walks up (tested, saved and reloaded).

**The warden after it is beaten.** The warden card shows a "Beaten" tag and says "You beat this warden. The way down is open, and there is no need to face the warden again." with the button **"Walk to the E rest area (30 min)"**. A rematch is **refused**
("you have beaten this warden: the way down is open"), rather than offered: a repeat adds nothing (a win pays no bio-mass or experience on its own and the floor below is already reachable). The warden still shows in the goals only when it is
not beaten; beaten and a floor deeper reached, the goals say "Go back down to the E rest area when you are stronger" (a `descend` step that walks there).

**The hunt** (`depths.hunt_*`, `start_hunt`, `finish_hunt`; the card is "Hunt" on the Main page under Today's floor). One button, **"Hunt one foe"**, shown on every rest area the monster can stand in. Before committing the card says:
*You find: one foe: rank E, level 5; The search: about 2 h; A win gives: experience and 1 bio-mass*; the goddess's line (`depths.text.hunt`), and "You can break off the fight on your turn, and nothing is lost. You can hunt as often as you like:
it only costs time."
- **The foe**: one stage of the floor's rank, at the floor's `foe_level`, drawn uniformly from the stages of that rank that the rank's labyrinth themes put in their rooms (`hunt_pool`: F 5 stages, E 6, D 6, C 4) and that a
  wild table can name by line (so the foe is built as a roadside hunt builds one, `wild._member`). **One foe**: no group, no adds, no ramp, no traps, no surprise.
- **Pace**: the foe's hit points and blows as a share of its stage at its level, config `depths.hunt.pace`: **F 0.4, E 0.8, D 0.8, C 0.8** (the floors' own pace is F 0.4, E/D/C 1.0). The rank, level and "one foe" are what Daryl
  asked to see before committing; the pace is on the card in the data (`hunt.pace`) but is not shown to the player.
- **The rules are the roadside hunt's**: the search takes the roadside's 20 beats (2 hours, `costs.hunt_wild`), the fight is seated and the player may flee on a turn (`flee`), experience is `wild.fight_xp` with the **over-level reduction**
  (a level 12 monster gets under half of what a level 1 gets from the same foe: tested), too hurt to hunt is refused ("you are too hurt to hunt: rest first", below `wild.hunt.hurt_share`). It goes through the same
  `encounters.settle` (new `underground=True`): no `wild.note` record of the region's creatures, no drops, no essence, and the fight screen says "Something found you in the Depths", not "on the road".
- **A win** gives experience and **bio-mass by the foe's rating** (`biomass_per_kill`: F 0.5, E 1, D 2, C 3). **A loss is a fall** (`fall.begin`, the wheel, one chance in three of dying), the same as on a floor. Fleeing costs nothing and pays nothing.
- **Unlimited**: hunts cost only time. The monster comes back to the rest area and sees **"Last hunt"**: the foe, its rank and level, experience and bio-mass gained (or "you broke off" / "you fell"), and a "Go on" that marks it read (`session.depths_told(player, "hunt")`). It is shown once.
- **A logged intent**: `payload={"depths": "hunt"}`; a hunt replays to the same result in a fresh world (tested).

**Small fix (from Daryl).** In the Rest panel each "Unavailable:" line now sits **under the button it belongs to** (Rest an hour, Rest until the floors refill; the sleep button has none), instead of one pile at the bottom.

**Wording fixes found while looking.** The opening of a Depths fight said "on the road"; it now says "in the Depths". The hunt's win line no longer repeats the fight's own log line.

**Files.** `depths.py` (`deepest_of`, `walk_beats`, `travel_refusal`, `travel_beats`, `start_walk`, `switch_floor`, `arrive`, `hunt_pace`, `hunt_pool`, `hunt_rep`, `hunt_refusal`, `hunt_preview`, `start_hunt`, `finish_hunt`; `can_enter`/`enter`/`finish_run`/`view`/`goals`
extended), `encounters.py` (`settle(underground=)`), `activities.py` (`depths_walk` and `hunt` finish), `cycle.py` (`_enter` passes the payload), `session.py` (`queue_depths` takes travel/hunt, `depths_told(what)`), `studio.py`
(`/api/player/depths` takes `to`, `/api/player/depths/told` takes `what`), `content.py` (validates hunt pace > 0 per rank, a hunt pool per rank, `walk_minutes` > 0), `content/config.yaml` (`walk_minutes`, `hunt.pace`, `text.hunt`), and the page
(`index.html` the Hunt window, `screen_depths.js`, `screen_location.js`, `screen_combat.js`, `player.css`). Tests: `tests/test_depths_walk_hunt.py` (14) new; `test_depths.py` and `test_monster_player.py` updated (the enter spy takes a payload; the floor list has a
"reached" state; the goals are floor, warden, hunt).

**Playing it: the scripted monster, with walks and hunts** (`play3.py` in the build's scratch: the L4 driver plus hunting; evolves at level 5; hunts instead of waiting when the day's floor is cleared; **runs the floor only at level >= the floor's foe level + 1,
else hunts**; faces the warden at warden level + margin; **walks back one floor after one lost fight, and returns when its level is at least the upper floor's foe level + 2**; seven lines times three seeds (the same seeds as the L4 table), stopped at the D rest area).

| | reached the E rest area | reached the D rest area | days to D, level | died on the way |
|---|---|---|---|---|
| L4, no hunt, margin 1 | 11 of 21 | 5 of 21 | day 7 to 9, level 12 to 14 | not recorded |
| **L5b, margin 1** | **19 of 21** | **10 of 21** | **day 4 to 6, level 12 to 13** | 11 of 21 |
| L4, no hunt, margin 2 | 15 of 21 | 4 of 21 | | |
| **L5b, margin 2** | **19 of 21** | **11 of 21** | **day 4 to 5, level 13 to 14** | 10 of 21 |
| L5b, **hunts only** (never runs a floor), margin 1 | 18 of 21 | 12 of 21 | day 7 to 9, level 12 | 9 of 21 |

D rest area survivors per line, margin 1 (L4 in brackets): ant larva 2 (1), marrow brood 3 (2), undead spirit 3 (2), cat 1 (0), elemental 1 (0), serpent 0 (0), blue slime 0 (0). Margin 2: ant larva 2, marrow brood 3,
undead spirit 2, cat 1, elemental 2, serpent 1, blue slime 0.
- **Hunting is nearly safe**: 290 of 293 hunts were won (margin 1; 332 of 332 at margin 2; 937 of 945 in the hunts-only run, 8 falls). The deaths are the floor runs on E and the wardens: in the hunts-only run (9 deaths) 3 died at the
  E warden, 3 at the F warden (blue slime twice, serpent once) and 3 on E before the warden. So a monster can now reach level 12 by hunting alone with few losses; the cost is days (7 to 9 instead of 4 to 6).
- **Hunting is also what makes the first days fast**: the F hunt (pace 0.4, foes of level 1) pays the level 1 rate for a level 1 monster, and a hunt takes 2 hours of search plus a short fight; in a first test run the ant larva was level 5 on the **first day** after 8 hunts. Level is limited
  by the over-level reduction, not by a cap: a level 5 monster hunting F foes of level 1 gets a fraction of the XP. **Flag for Daryl: with unlimited hunts the first F rank levels cost hours, not days.** If that is too fast, the knob is the hunt's search time (`costs.hunt_wild`, shared with the roadside)
  or a separate Depths hunt time; I did not add a cap.
- Blue slime still dies at the E floor in every seed (no growth on its evolution path, see 4b) and the serpent line is mostly lost to the first E fights: the lines that were weak in L4 are still the weak ones.

**Daryl's case, simulated** (margin 0: the driver faces the F warden at level 4, the warden's own level, "just barely", then plays the cautious policy above; 7 lines times 3 seeds). 11 of 21 got through the F warden and stood at the E rest area at level 4
(the other 10 never got there: they were lost on F, the warden at equal level being a coin flip with a one in three death on a loss; that is the F warden, not the soft lock). **8 of those 11 found the E floor too hard and walked back to F** (30 minutes),
hunted and cleared F, and **were back on E at level 7 within 0 to 1 days** (left E on day 1 or 2 at level 4 to 6; standing on E again the same day or the next; the walk is 30 minutes each way). The soft lock is gone: every monster that was too weak had a way back,
and recovered in about a day. What the run does not fix: of the 8 who returned only 1 (undead spirit, at day 4, level 11) went on to the D rest area; 7 died on the E floor after coming back at level 7, because the driver goes straight into the floor
at level 6 or more and the E floor's fights (pace 1.0, level 5 foes) are lethal for a level 7 body with no growth, and a loss on E is a one in three death. In all, 2 of the 21 reached D at margin 0 (day 3 to 4, level 11). Before L5b a monster in that position could only wait; a human reading the foes' level would go back and hunt longer.

**Flags for Daryl.**
- **Hunt pace** F 0.4, E 0.8, D 0.8, C 0.8 (the coordinator is checking these numbers with Daryl). They were not tuned: measured as above, hunts are won 99% of the time at these paces, so a hunt is almost risk free. If that is too soft, raise E/D/C toward 1.0 (config `depths.hunt.pace`).
- **Unlimited hunts** make the first levels hours, not days (above). The knob is the search time.
- **No warden rematch.** A beaten warden's button is a walk to the next floor; I did not offer a rematch because it pays nothing. Say if you want one (for bragging, or the warden's drops once there are any).
- **No format bump** for L5b: the new record keys are read with defaults (so old format 11 saves load: current floor is furthest).
- **Walking is a pure time cost** (30 minutes a floor, nothing on the way). A refill that falls during a walk is simply applied on arrival.



## 4e. XP-up: a kill pays more for a foe above you, and a foe shows its line (built)

Two changes from Daryl's playtest. The rule itself is general (MONSTERS_G12.md 3.8, "Punching up"); this is how it reaches the Depths and what the page shows.

**The punch-up bonus** (`xp_rules.punch_up_mult`, config `xp.punch_up: {enabled: true, per_level: 0.10, max: 2.0, players_only: true, biomass: true}`). A kill pays times `1 + 0.10 x (foe level - your level)` when the foe is the higher, never more than x2.0 (ten levels or more
above). The multiplier is 1.0 at or below your level (the existing over-level penalty, `wild.hunt.xp_gap`, stays as it was: it is a separate rule for foes far below). Table: 0 above x1.0, 3 above x1.3, 6 above x1.6, 10 above x2.0, 15 above x2.0.
- **Players only.** `players_only: true` means only a person with `controlled_by` set (the player's own character, a human or a monster) gets it. CPU people, a companion in the player's party and every CPU in the world are paid as before.
- **Per member, after the split** (Daryl's decision). A hunt's pool is divided among the party first (`encounters.settle`: `fight_xp / n`), and the bonus rides on each member's own share by comparing that member's level with the foe's, not the party's best level
  (`wild.fight_xp_parts(content, who, members, share)` is called for each member). A dungeon run does the same per foe killed per member (`expedition.run`: `f.xp / len(sharers)`, then each member's own multiplier).
- **Which foe level.** A hunt: the level the creature is met at (`rep["level"]`), each foe of a group at its own level. A line room (every Depths floor, a warden, a line's room in an ordinary dungeon): the room's `level`. A **flat-stat room** (an ordinary dungeon's monster, which has no level of its own): the level the fight screen
  shows it at, the dungeon's rank in a line-up (`wild.RATING_LEVEL`: F 1, E 3, D 6, C 10, B 15, A 22). That keeps the bonus consistent with the number the player sees, and it makes the bonus small for ordinary dungeons; a stronger reading (`xp.tier_rule.rank_level`: F 2, E 8, D 16, C 28, B 42, A 60) is one line if Daryl wants it
  (flagged). With the tier rule on, a fight pays at most `cap_levels` levels in all, and the bonus rides on what the cap leaves (a hunt: each foe's bonus on the capped total; a dungeon room: the average multiplier over the foes beaten in that fight). Off or on, the bonus works the same way.
- **Bio-mass.** A monster player's bio-mass from a kill is multiplied the same way (`biomass: true`): the Depths floor and the warden by each foe's level (`record["kill_levels"]`, kept beside `kills`), a Depths hunt by the foe's level. The hunt card's "A win gives" line shows the bio-mass a win would pay *this* monster
  (the bonus counted) and the note; it says "0.65 bio-mass (x1.3 for beating a stronger foe)" for a level 3 monster hunting a level 6 foe.
- **Where it shows** (`xp_rules.punch_up_text`: "x1.3 for beating a stronger foe", with the real multiplication sign): the fight's conclusion (a small green note under XP: `outro_of` reads `rewards["bonus"]`), the run card (Experience "132.1 (x1.2 for beating a stronger foe)" and the line "You got 132 experience (x1.2 ...) and 3.6 bio-mass"), and the Depths hunt result
  ("+43.76 (x1.3 for beating a stronger foe)"). For a run the multiplier shown is the run's total experience over what it would have been without the bonus (the average over the foes beaten); the record keeps `xp_bonus` ({id: experience the bonus added}) only when there was one, so a world with no bonus keeps its run records as they were (the dungeon digest holds).

**The line beside a foe's name.** A line creature is named only by its stage ("Hatchling"), so the page now shows its line small and muted next to it: "Hatchling  SERPENT LINE", "Larva  MARROW BROOD". It is a field on the combatant (`Combatant.line`, set in `wild.combatant_of_wild` and `combatant_of_stage` from the line's `label`)
that the fight tape's line-up and summon events carry as `line`, only when the stage's name does not already say it (`wild.line_tag`: skipped when the line's name is inside the creature's name or the other way about: "Blue slime" in the Blue slime line, "Zombie hunk" in Zombie, "Spirit" in Undead spirit, "Skeleton knight B" in Skeleton).
Everything that builds a line creature gets it: roadside hunts, line rooms in ordinary dungeons, the Depths' floors, wardens and hunts, summoned drones. It is shown in: the VS screen's foe box, the foe cards, the hover tip, the line-up line and the line-up card in the log, the conclusion's "Brought down ...", the Depths hunt result and warden preview and confirmation, and the
"fight or retreat" prompt of an unmapped dungeon room (`prompt["lines"]` parallel to `foes`; not covered by a test, no screenshot). **Not** in every combat log line ("Bloop strikes Hatchling: missed"), which would only crowd them; not in the hunt preview (the foe is not drawn until the search is over); and the run summary names no foes, so there is nothing to add there.
Your own side has none. A foe far beyond you still shows its line (its name says no more than it did).

**Files.** `xp_rules.py` (`punch_up_mult`, `punch_up_biomass`, `punch_up_text`), `wild.py` (`fight_xp_parts`, `foe_level_of`, `line_label`, `line_tag`, the line on the combatants), `encounters.py`, `expedition.py`, `depths.py` (hunt result and preview, run bio-mass, warden `line_label`), `combat.py` (`Combatant.line`, `set_rewards(bonus=)`, the conclusion's `xp_bonus`
and `xp_bonus_text`, `finished[].line`), `runsummary.py`, `content.py` (validates `xp.punch_up`), `content/config.yaml`, and the page (`screen_combat.js`, `screen_depths.js`, `screen_dungeons.js`, `player.css`). Tests: `tests/test_xp_up.py` (26). No save change (format stays 11): the new keys are in records and events only.

**Flags for Daryl.**
- **Flat-stat dungeon foes** get their bonus from the level the fight screen shows (rank E is level 3, D 6, C 10), so an ordinary dungeon pays a small bonus (a level 3 character in a rank D dungeon: x1.3). The Depths' line rooms and hunts use real stage levels and pay more. If you want the ordinary dungeons to reward punching up as much, switch the flat monsters to `xp.tier_rule.rank_level` (E 8, D 16, C 28): a one-line change in `expedition.foe_level`.
- **The bonus compounds with the Depths' own pace.** A hunt's foe is at the floor's foe level whatever the monster's level, so a low-level monster hunting a higher floor gets the bonus on foes made easier by the hunt pace (F 0.4, E/D/C 0.8). The cap (x2.0 at ten levels) keeps it bounded; a monster four levels under the floor hunts for x1.4.
- **Hunts are unlimited**, so the bonus makes hunting a floor above your level the fastest way to level (measured in the L5b playthrough: hunting is won 99% of the time). If that is too good, lower `per_level` or `max`, or the hunt pace on E, D and C.
- **Players only for now** (`players_only: true`): turn it off to give the same bonus to CPU people (companions, the world's adventurers), which would move the digests.
- **Not covered:** the "fight or retreat" prompt of an unmapped dungeon room carries `lines` (code, no test, not on a screenshot); the labyrinths are mapped, so the Depths never ask it.


## 4f. E1: the monster pack (built)

From Daryl's Explore design ("limit pack size based on monster rank"; "standard CPU monster growth options for now"). E1 is the pack itself; nothing in the game recruits yet (E2 does). Code: `monster_pack.py`
(the name `pack.py` is the inventory's Pack window, MENUS_G7), the page's `screen_mpack.js`.

**What a pack is.** A player's monster may keep a few creatures that fight beside it. Each member is a real person of a monster line (a line, a stage, a level, body parts, skills; the same build a
wild creature gets, with the parts of every stage it came through) that the computer plays. Members are **not in `world.npcs`**: they are kept on the player's own record, `person.depths["pack"]` (a list
of NPC objects, ids `<player id>-pack-<n>`, each with `depths["pack_of"]`). So the world neither sees nor counts them, no pass of the day touches them, and a world with no monster player cannot move
(the digests held). The few places that must find one by id ask `monster_pack.member_of`. `person.depths` also holds `pack_next` (the next id's number) and `pack_log` (the last 12 lines of pack news).

**How big** (config `depths.pack.size`, by the rating of the monster's current stage, members not counting the player): F 1, E 1, D 2, C 2, B 3, A 4. A rating that falls (a branch to a lower
rating) takes no one away: the extras stay until one is lost or let go, and nobody new joins until the pack is under the cap again (the Pack window says so: "more than your rank allows"). I could not
find a cleaner rule: sending the extras away would punish a player for a branch they were offered, and refusing the branch is not a rule the evolve screens have. A save with no `depths.pack` config
uses the same numbers from the code, so a format 11 save from before E1 loads with an empty pack and the same caps and **no format bump** (format 11 is still the Depths' own).

**The engine's door.** `monster_pack.recruit(world, content, person, line, stage, level, name="")` is the only way in: it checks the person is a player's monster, the cap, and the line and stage, and
returns `{"outcome": "joined", "member"}` or `{"outcome": "refused", "reason"}`. A member's name is one word from the person-name syllables (a stream of its own), never the player's or another member's.
There is no recruit button.

**Fighting.** In every fight of the Depths the living members stand on the monster's side: a floor's rooms and a warden's hall (`depths.enter` makes the party the player plus the pack; the run is
`expedition.run`, unchanged apart from finding a member by id) and a hunt (`encounters.settle(underground=True)` takes the pack as its companions). **A warden has no allies of its own, and the pack
goes in with the player** (the warden's hall is one boss room, one foe). Members have no seat: the computer plays them. They fight, flee and retreat with the party.

**Sharing.** As a party shares. Experience: each member standing takes its own share of the pool, by its own level (the tier rule, `xp_rules.pay`, is per person), and the punch-up bonus rides on
the player's own share only (`players_only: true` already means a person with `controlled_by`, so a member never gets one). Bio-mass: each foe's bio-mass is divided among those standing when it
fell (`record["kill_sharers"]`, a hunt's `earners`); the player's part times the punch-up bonus goes to the monster, a member's goes on the member (`person.biomass`, for its own evolutions). The
hunt result and the run card say what each member earned ("Murar earned 12 experience.").

**Growth.** By the computer's rules, unchanged: the evolution loop of the world's brood is now `monsters.evolve_one(world, content, person, cycle)` and `evolve_monsters` calls it for each person; a
pack member goes through the same function once a day (the world's daily pass) and right after each run or hunt (`monster_pack.grow`): a branch first, the next stage of its line, a rebirth at the top
of a line that allows it; each evolution grows its parts by the same random draw. What it says ("Murar branches into Worker ant.") goes to the pack's log, not the world's events. A member keeps the
name it was given (`monsters.refresh_name` leaves a pack member's and a player's alone). Members level from their shares through `_grant_xp`, which finds them by id; no event for the world.

**Death.** Permanent. A member at no hit points when a fight is over is dead: in a run it goes down, stays down, and `expedition.run` takes it out at the end as a downed fighter (the death
draw is still taken for everyone, so the run's random stream is the same; a pack member just does not survive it); on a hunt it falls in `encounters.settle` (a companion of the roadside is left
hurt, a pack member is not). `monster_pack.bury` removes the dead from the pack, and the run card says "Murar did not come back." A flight does not save a member who was already down.

**When the player falls.** The wheel is the player's alone (`fall.py`, unchanged). The members who went down are dead; the ones standing stay with the player's body, and the fall screen says so:
"Murar waits with you. If your legend goes on, they stay at your side; if the wheel takes you, they scatter into the dark." If the player dies (`succession._die`) the pack scatters: the list is
emptied and nothing is kept.

**Rest and mending.** A member heals and regains mana when the player does: an hour's rest (a share), a night's sleep or the rest until the floors refill (everything), and the slow mending and mana of
every beat (`combat.recover_wounds`, `mana.regenerate` call `monster_pack.recover` and `.regen`).

**The page.** Main (the Depths) has a Pack card under Mutations: "1 of 2 places filled", each member's name, stage, level, hit points and mana, and **Open Pack**. The menu bar's Pack slot is the
monster's Pack (the human's inventory Pack is hidden for a monster: it carries nothing; a human sees no monster Pack); its window `win-mpack` ("Your pack") shows each member in full: species, rank,
line, hit points, mana, experience, bio-mass, which row, evolutions, what its next evolution wants, the parts and skills (folded), **Rename** (a name box) and **Let go** (a confirmation: the only
thing here that cannot be taken back), then the pack's news. `GET /api/player/pack_members`, `POST /api/player/pack_members {do: "release"|"rename", member, name}`; both are instants (`Intent` kind
`pack`, logged as the party's joining is, so a replay does the same) and are refused while the monster is away on a run or a hunt, or its fall waits. Members appear on the player's side of every fight
screen (the line-up, "Your side").

**Not done, on purpose.** The warden's text says the pack fights beside the monster; the combat screen needs nothing new. The People, Journal and Lore windows do not list the pack. A member
cannot be given orders (computer-played). No pack on the surface yet: the record travels with the monster out of the Depths, and its cap follows the stage's rating, but nothing above uses it.

### E2: Hunt becomes Explore (built)

Daryl's seventeen results ("yes to all the ideas"), with the coordinator's notes. Code: `explore.py` (new, the draw, the cards, the choices and the fights), `depths.py`, `encounters.py` (`settle(arena=...)`), `activities.py`, `cycle.py` (the egg's day),
`expedition.py` (what the monster carries into a warden or floor fight), `session.py` (two new `what`s), the page (`screen_depths.js`, `screen_location.js`, `index.html`, `player.css`). **Save format stays 11**: the new keys on `person.depths` (`explore`, `effects`, `egg`) are read with defaults, so an old save loads.

**Flow.** "Hunt" is "Explore" on every rest area. The preview says what it is: the search time (the hunt's, `time.durations.hunt_wild`, about 2 h), "anything may find you", and that a fight can be broken off on your turn.
The search is a shift (kind `hunt`, `explore: "search"`). When it ends **one result is drawn** (the world's seed, the monster and the beat the search began at, so a replay draws the same) and one of three things happens: a fight begins at once (a plain hunt, an ambush), the result is told on a short card (nothing, a clash of titans, a pool),
or a **System card** is kept on the monster (`depths["explore"]`) and shown on the main screen with its choices, the foe's name, line, rank and level, and what each choice costs or risks. A choice is an intent, `{"depths": "choose", "to": <choice id>}`, logged like every other. A choice that starts a fight starts it one beat later
(a shift, `explore: "fight"`, `depths.explore.fight_beats`) and goes to the normal fight screen; anything else is paid at once. What came of it is told on the hunt's result card (`depths["hunt_result"]`, now carrying a title, a text, lines, a count of allies and a kind), with Go on.
While a card waits **nothing else can be started** (a floor, the warden, a hunt, a new Explore and a walk say "decide what you found first"; resting and sleeping stay allowed), and the main screen's goal is "Decide what you found". Every choice that cannot be made says why under its button (a full pack, an egg already held).
Every result and every choice is therefore a logged intent plus one seeded draw: replay needs nothing more.

**Odds** (config `depths.explore.odds.<rank>`: a weight per result per floor; the table is the real draw, 1,000 draws per floor, as the test measures it). The warden's marks are removed from a floor's draw once that floor's warden is beaten; surface scouts are drawn only on the floors in `explore.scouts_on` (C), whatever the weights say.

| result | F | E | D | C |
|---|---|---|---|---|
| hunt (plain one-foe hunt) | 26.3% / 241 | 25.0% / 230 | 23.0% / 211 | 21.4% / 195 |
| wounded giant | 4.4% / 48 | 4.5% / 48 | 5.3% / 57 | 5.4% / 57 |
| baby monster | 7.0% / 83 | 6.2% / 72 | 5.3% / 62 | 4.5% / 46 |
| clash of titans | 4.4% / 47 | 4.5% / 48 | 4.4% / 40 | 4.5% / 41 |
| sleeping den | 5.3% / 54 | 5.4% / 50 | 5.3% / 50 | 5.4% / 50 |
| rival | 5.3% / 43 | 6.2% / 61 | 7.1% / 69 | 7.1% / 67 |
| stalked | 5.3% / 46 | 5.4% / 48 | 6.2% / 53 | 6.2% / 53 |
| ambushed | 5.3% / 60 | 6.2% / 75 | 7.1% / 84 | 7.1% / 84 |
| guarded clutch | 3.5% / 40 | 3.6% / 43 | 4.4% / 49 | 4.5% / 52 |
| shed husk | 6.1% / 69 | 5.4% / 58 | 5.3% / 60 | 4.5% / 43 |
| carcass | 5.3% / 54 | 5.4% / 54 | 5.3% / 53 | 5.4% / 62 |
| swarm | 3.5% / 38 | 4.5% / 44 | 4.4% / 48 | 4.5% / 48 |
| two monsters fighting | 3.5% / 37 | 3.6% / 38 | 3.5% / 41 | 3.6% / 41 |
| warden's marks | 3.5% / 34 | 3.6% / 41 | 3.5% / 35 | 3.6% / 41 |
| surface scouts | 0 | 0 | 0 | 3.6% / 34 |
| glowing pool | 4.4% / 47 | 4.5% / 39 | 4.4% / 38 | 4.5% / 36 |
| nothing | 7.0% / 59 | 6.2% / 51 | 5.3% / 50 | 4.5% / 50 |

**The results and their choices** (numbers are config `depths.explore.*`; every text is config, two or three variants each, in the goddess's voice):
1. **Hunt**: the old one-foe hunt, unchanged (it still pays through `depths.finish_hunt`).
2. **Wounded giant**: a foe a stage above the floor's rank (level F 3, E 9, D 17, C 28), at half hit points with one random status. *Steal the kill*: the monster and the pack against it, full XP and bio-mass. *Join the raid*: four temporary computer monsters of the floor fight beside the party and
   take their share (XP and bio-mass split among all living members; an ally that falls takes its share with it). *Slip away* (added by Thane; a card should not be a trap): back to the rest area at no cost.
3. **Baby monster**: a level 1 monster of a line the floor's hunts draw from. *Eat it*: its bio-mass. *Take it in*: it joins the pack (`monster_pack.recruit`, level 1); a full pack refuses and says so, and the other choice stays.
4. **Clash of titans**: no choice and no fight; XP only (what a kill of the floor's giant, at the next rating, pays, times 0.6), to the monster and to each pack member.
5. **Sleeping den**: three foes of the floor (config `den.count`). *Surprise attack*: a fight against the group, all stunned for two turns; a win pays half as much again in bio-mass. *Steal their food*: no fight, bio-mass (per floor). 
6. **Rival**: a creature of the floor at the monster's own level. *Challenge*: a fair fight; a win offers a second card (take the rival in, or eat it: bio-mass). *Ambush*: it starts at 80% HP. *Avoid*: back to the rest area.
7. **Stalked**: a foe of the floor has tracked the monster. *Lure it*: the stalker is led into another monster's territory and arrives hurt, at 55% HP (`stalked.lure_hp`). *Face it*: a plain fight.
8. **Ambushed**: no choice; a foe of the floor, and the monster begins under a status or at lower HP (a list in config, one drawn).
9. **Guarded clutch**: *Sneak an egg*: a Dexterity roll; success holds an egg, which hatches **two days later** (config) into a level 1 member of the guardian's line's first stage, if the pack has room; a full pack on the day makes the egg wait and the main screen says so; one egg at a time. Failure is the guardian's fight.
   *Smash the clutch*: bio-mass, then the guardian's fight.
10. **Shed husk**: *Consume*: bio-mass, and a 25% chance of lingering poison carried into the next fight (shown on the main screen). *Leave it*.
11. **Carcass**: *Feed*: bio-mass, no fight. *Wait for its hunter*: the hunter comes, and the monster has the first turn.
12. **Swarm**: six to eight foes of one kind, far below the floor's level (per-floor pace multiplier F 0.3, others 0.5). *Wade in*: a fight, XP for each. *Hide*: time passes (a wait shift).
13. **Two monsters fighting**: pick a side; the one helped fights beside the monster as a temporary ally against the other. If both survive, the helped one offers to join (a second card: *It joins*, cap permitting, or *Part ways*).
14. **Warden's marks** (not drawn once that floor's warden is beaten): *Study* (reveals what the warden does; **+10% damage in the next warden fight**, carried and shown on the main screen until used) or *Mark over* (draws two or three foes).
15. **Surface scouts** (C only): *Hide*: a short passage of lore about the world above (variants in config). *Ambush*: a fight against a human (a swordsman or a pikeman) at the monster's level times `scouts.level_share` (1.0), built with the same builders a recruit uses (`character.initialise`, `recruitment.adventurer_kit`, `gear.make_item`; the kit is removed from the world after the fight, the human never enters `world.npcs`); a win pays a flat 8.0 bio-mass (`scouts.biomass`).
16. **Glowing pool**: *Drink*: mana restored in full, a 30% chance of a buff and a 15% chance of a status carried into the next fight (`pool.buff_chance`, `status_chance`). *Leave it*.
17. **Nothing**: time passes, a line of flavour.

**What needed new engine code** (everything else reuses statuses, first turn, starting HP, the pack and the run records):
- `encounters.settle(..., out=None, arena=None)`: a runtime-only (never saved) `arena` of prebuilt foes, foe text and name, **temporary party fighters** that share the XP and bio-mass pool and are lost with it, a `setup(own, party, foes)` hook called just before the fight (statuses, starting HP, first turn, stunned groups), reward members, share and learn flags. `out` also returns the allies that stood and the HP.
- A store of **carried effects** (`depths["effects"]`: poison, pool buff or status, warden study) applied to the matching fight only (a hunt's fight, or a warden fight, including a real warden run in `expedition.run`) and then removed; the main screen lists them.
- The **egg** (`depths["egg"]`) and its day (`explore.daily`, from `cycle`'s daily pass).
- A **human scout builder** (above) and the extra follow-up cards (`rival_won`, `ally_joins`).
- A **pending card** that blocks every other depths action.

**Rewards follow the existing rules**: the XP-up bonus (players only, the monster's own share after the split), the floor's bio-mass table for foes (with `biomass_above` for B and A), the pack shares every fight, a lost fight is a fall.

**Scripted playthrough with Explore in place of Hunt** (7 lines x 3 seeds, the L5b driver with margin 1; the choices follow simple rules in the driver, `play4.py` in the scratch directory: the bold choice by default (raid the giant, take the baby in, attack the den, ambush the rival, lure the stalker, sneak an egg, consume the husk, wait for the carcass's hunter, wade into the swarm), but the safe one (leave, avoid, steal, hide, feed, smash) whenever HP is under 60%, and for the den and the swarm unless the monster is two or three levels above the floor's foes):

| | L5b (hunts only) | E2 (Explore) |
|---|---|---|
| reached E | 19 of 21 | 18 of 21 |
| reached D | 10 of 21 | 6 of 21 |
| died (a fall that ended the monster) | 11 of 21 | 15 of 21 |
| day and level at D | days 4 to 6, level 12 to 13 | days 5 to 7, level 12 to 13 |

Explore pays less XP per search (only about a quarter of the draws are plain hunts, and a search is the same two hours) and its fights carry more risk, so fewer monsters reach D than in the hunts-only table. This was after two rounds of tuning (the swarm is one kind of foe at a low pace on F; the driver stops taking the den and the swarm unless it is strong enough, as a player would); 
the first untuned run reached D 4 of 21. Results seen across the 21 runs: hunts 123 (122 won), baby 42, stalked 33, nothing 31, husk 31, den 30 (17 fought, none lost), rival 30, carcass 28, pool 22, ambushed 21, two fighting 21, wounded giant 20 (all won), marks 19, ally joins 19, titans 18, swarm 18 (12 fought, none lost), clutch 13 (8 fought). Falls totalled 33; only 2 came from Explore results (a plain hunt and a carcass), the rest were floor runs and wardens. A pack member was held at some point in 16 of the 21 runs (the cap on F and E is one). Challenge over safety (Daryl's rule): the numbers are left as they are, and the odds and fights are config.

## 4g. F1: fleeing in mapped dungeons (built)

From Daryl's playtest: the Retreat button in a dungeon fight was always crossed out ("There is no retreat from this fight"). The cause was one line in `expedition.py`: `can_flee = not sealed and (not mapped or room_seat is None)`, "a map's only way out is the start room". Every current dungeon and every Depths floor is mapped,
so a seated player never could, while a computer party (no seat) fled the same rooms as it was losing. Code: `combat.py` (`flee_chance`, the roll in `fight`, the options a seat is shown), `expedition.py` (the rule and the fall back), `maps.py`/`screen_dmap.js` (the FLED tag), `screen_combat.js`
(the Retreat row), `content/config.yaml` (`combat.flee`). Test: `tests/test_flee.py` (21).

**The rule (Daryl's choice).**
1. **Where.** A player's Retreat works in any room that is not sealed: ordinary dungeons and Depths floors, mapped or not. Sealed rooms still refuse and the button says why ("There is no retreat from this fight."): a castle's guard rooms and its vault, and the Depths' warden hall (all `room.locked`, which seals the party from the room it enters).
   Root still blocks outright (the row is crossed out and says "You are rooted and cannot get away."; choosing it anyway only logs "is rooted and cannot retreat").
2. **The chance.** `flee_chance(cfg, actor, enemies)`: `base + per_speed_point x (the fleer's own speed - the fastest foe still standing)`, kept between `min` and `max`. The speed is the engine's turn-order speed (`combat._speed`, so haste and slow count). One fighter's own speed against the *fastest* standing foe, not an average: the quickest pursuer is the one who cuts a runner off, and a downed foe is not a pursuer.
   Config `combat.flee: {base: 0.6, per_speed_point: 0.02, min: 0.15, max: 0.95}`: an equal-speed fleer gets away 60% of the time (measured over 2,000 fights: 59.8% at equal speed, 79.8% ten points faster, 38.8% ten slower); each point of speed is two points of chance, the same step as `hit_per_speed`; ten points faster is 80%, ten slower 40%; the floor is 15% and the ceiling 95%.
   The Retreat row shows the number ("About 60% to break away.") and so does its tooltip.
3. **A failed attempt** uses the turn. The log says "Bloop tries to break away, but Spirit cuts off the retreat." (the fastest standing foe is named) and the fight screen's tape has a `flee_failed` event (actor, the foe's key and name in `id` and `label`; documented in the tape's docstring and COMBAT_FEEL.md). The next turn offers it again.
4. **Where the party ends up** (a mapped dungeon, a player's party): in the room it came from, the previous room on its path (the start room if it was the first). The run does not end. From there it can walk back and leave, rest in a camp it cleared, or try the fled room again; the "which way" question is asked in the landing room with the fled room among the ways, and the map tags the fled room FLED.
   **The fled room is as it was, with two honest exceptions**: the foes it had beaten before breaking away stay beaten (otherwise leaving and returning would farm the same foes; the experience for them was already paid), and a trap that had gone off does not spring again. The rest of the foes **stand again at full health**, not with the damage the party did: the foes are rebuilt each time a room is played, so healing needs no state (keeping damage would need a saved record
   of each foe in each fled room, in a run that is played to its end in one go). The party keeps its own damage, mana and potions spent. The room is not counted as cleared (`rooms_cleared`) until it is won, and a floor's `cleared` list (the Depths' cleared-today state) is only written by a won room, so a flight leaves it alone.
5. **Who it applies to.** A computer party's decision (`flee_base`) is as it was: no roll, no extra random draw, and on a map a computer party that flees still ends its run ("retreated"), so every digest is as it was. The roll is in the controlled fighter's retreat branch of `fight()`, which roadside hunts, Depths hunts and Explore fights share with the dungeons, so **they roll the same chance** (a test hunts and breaks off). Battle, the Proving Hall tests and tester fights pass `can_flee=False` and are not affected.
6. **Pack and temporary allies** flee with the player: a flight ends the fight for the whole party (pack members, raid allies, and a computer mate in a dungeon party), as a retreat always has, and they never call it themselves while a player stands (below). A test flees a Depths floor with a pack member standing beside the monster, and checks the party in the fight view and the pack afterwards.

**Only the player calls the retreat (Daryl).** When a player-controlled fighter is on their feet in a fight, no computer member of that side calls the retreat on its own: pack members, a raid's temporary allies, companions and party CPUs all follow when the player flees. `flee_base` (a computer side's decision, 40% a turn once the party is below a quarter of its hit points) applies only to a side with no player in it, so a fully computer party behaves exactly as before. It holds in every fight that goes through `fight()`: mapped dungeons, lines of rooms, hunts and Explore.
(Before this, opening the retreat on maps would have let a losing pack member pull the monster out of a fight; the first F1 build had that consequence and Daryl ruled it out.) One detail not in his words: a player who is *down* cannot call anything, so while they are down the computer members may call it by `flee_base`, as in any computer party.

**Not done, on purpose.** A flight from a fight in a line of rooms (an unmapped dungeon) still ends the run, as before (its question is "fight or retreat" before the fight, and a retreat leaves). A computer party's flight on a map does not fall back and go on: it leaves, as it did. The speed used is the fleer's own, not the party's slowest. A foe is never given a chance to chase and strike as the party leaves (the failed attempt is the cost).

**Checks.** Tests: `tests/test_flee.py` (21): config numbers; the chance at equal, faster and slower speed, the fastest-foe rule, downed foes ignored, haste and slow, min and max; the rate over 300 fights at equal speed and the ordering by speed; a failed attempt uses the turn and names the foe (log and tape); a clean one ends the fight; root blocks and says why; the options carry the chance (and the reason when sealed); a computer party never rolls the player's chance; no computer member calls the retreat while a player stands, and one does when the player is down or when no player is in the fight at all; a map room can be fled and the party lands in the room it came from (and the map tags it); the fled room stays uncleared and is fought again, with its beaten foes still beaten;
a failed flight goes on fighting; sealed rooms refuse; a Depths floor flight takes the pack along and leaves the cleared-today list alone; a hunt rolls and breaks off.

## 4h. B1: bio-mass buys extra parts (built)

See `docs/MONSTERS_G12.md` section 17 for the rules, prices and code. In the Depths: Evolve now costs at least 1 bio-mass at every stage; after the three normal parts the pick screen offers "Buy another part: N bio-mass (you have M)" (E 2, D 4, C 8, B 12, A 20 for the first, then 50% more each); the bio-mass left over carries to the next evolution. Players only. Scripted playthrough: reached D 11 of 21 with buying (10 of 21 without), mean 2.25 extras per evolution.

## 5. Flags: hard, unclear, or needing Daryl

1. **Bio-mass (resolved in L3).** Daryl adopted `biomass_per_kill`: a foe beaten on a floor gives F 0.5, E 1, D 2, C 3 (config `depths.biomass_per_kill`; the Depths only, the world's
   monsters feed as before). The run summary and the rest area show it. A cleared F floor of 3 fights (4 to 5 foes) pays 2 to 2.5; measured, a monster that reached the E floor had 7 to 9.
2. **Experience, estimated** (current rules: `xp_cost` 60 at level 1, 79 at 5, 126 at 12, 248 at 22, 427 at 30; total to reach level 32 is 6,123 and to reach 22 about 2,700). A floor's
   foe experience when every room is cleared, from generated floors at each rank's middle strength (30 floors a rank; foes at the ladder level F 1, E 5, D 12, C 22):

   | Floor | Rooms | Fights | Foe XP, whole floor | Levels |
   |---|---|---|---|---|
   | F | 4 | 3 | 84 | 1 to 5 in about 3 to 4 days |
   | E | 5.4 | 3.1 | 146 | 5 to 12 in about 6 days |
   | D | 7.4 | 4.1 | 444 | 12 to 22 in about 4 days |
   | C | 13.4 (castle) | 7.7 | 2,158 | 22 to 32 in 1 to 2 days |

   So **about 14 to 16 game days of clearing each floor once a day**, and unlimited attempts at the warden do not add experience. This is an estimate from what `dungeon.generate` makes at those
   strengths, not a measurement of a monster playing: the real number depends on the floor strengths L3 sets (rooms and fights follow strength) and on how often the monster loses.
   **Measured in L3** (scripted monster, `drive.py`/`play.py` in the build's scratch: it uses the first usable ability, retreats below 60% hit points, rests an hour when under 90%, sleeps
   when the floor is done, and faces the F warden at level 5): every survivor of the F floor stood at the E rest area at **level 5 during the third day (day index 2)**, after 5 to 9 runs,
   not in 3 to 4 days: foes of the F floor at pace 0.4 give the same experience as full ones. The E, D and C floors were not played (the driver is too crude for them). The rest of the estimate stands as an estimate.
   **Survival is the lever, not days.** A level 1 monster loses a fight and falls (one in three dies at the wheel). Seven lines times three seeds, to the E rest area:

   | F `pace` | survived | note |
   |---|---|---|
   | 0.7 | 3 of 21 | per fight (blue slime, 40 floors) won 75%, wiped 25% |
   | 0.5 | 7 of 21 | |
   | **0.4 (shipped)** | **12 of 21** | cat line 0 of 3 at every pace: the driver misplays it, or it is fragile at level 1 |
   | 0.35 | 14 of 21 | |

   The driver is cruder than a player, so these are floors on survival, but the unplayed levels' risk (E, D, C foes are full strength, pace 1.0) is not measured. Daryl's rule is challenge
   over safety: `depths.floors.F.pace` is the one number to move. The world's hunts use full strength; the first floor is the one place a level 1 body is under 1.0.
   Two things move it: **a dungeon pays no gap penalty** (a hunt pays a quarter once the hunter is four levels over; a room's experience is flat), so farming a lower floor pays in full;
   and the C floor holds most of the experience because a castle's guard rooms are fights. If Daryl wants the slope gentler, floor strength is the knob.
3. **Placement (resolved in L3).** The monster still stands in the capital in the world's data, but `locations` skips it (`place_index`, `site_index`, `note_met`), and the page shows the Depths'
   rest area instead of the capital's menus; bed rows are one "Sleep here" row. After it comes out, the world sees it at the capital's square again (the surface is not built).
4. **A monster cannot join a CPU party or the guild run.** `expedition.form_party` refuses anyone who is not a human or of the combat caste, and `is_human` is false for a monster. L3 (done) runs the
   Depths with its own entry (solo), not through `form_party`; summons still join as allies.
5. **Mana at level 1 is small** (6 to 8 for an F stage: 3 or 4 of the stage's 1 to 2 mana actives a fight; it recovers each cycle). Larger stages carry more (12 at E, 20 at D, 90 at a sovereign).
6. **First-hour text (done in L3).** The waking words are config `depths.text.wake` (the goddess's voice), shown in the rest area until the first descent; each rest area has its own line.
7. **A monster's coin.** It has none (a purse of 0); the Pack and sheet still show a coin line. Whether a monster earns or carries coin on the surface is for the surface gameplay talk.

8. **Left open by L3.** (a) The Evolve card shows the need or "ready" and its button is a disabled placeholder until L4. (b) Nothing is carried out: loot is not paid underground (no pack), a monster
   has no coin. (c) The Journal's Dungeons tab is still shown for a monster below (it lists nothing). (d) The C floor is a castle (guard rooms are sealed): once past the first room a monster
   cannot retreat there. (e) A warden is met at the top level of its rank, which for the F warden (Spirit, level 4, a psychic wail that hit a level 16 body for 27) is far above a level 1 monster:
   the gate is meant to be earned, the test is that a level 5 monster can win it (the scripted ones did, at level 5 and above). (f) The day boundary is 00:00 (the clock's own); a monster that
   sleeps at 06:00 wakes on a new day with the floor refilled. (g) The scripted driver's failures at the cat line: investigated in L4, see flag 10.

9. **A branch gives no growth (L4, needs Daryl).** `monsters.branch` (also what CPU monsters use) moves a creature to another line's entry stage, paying the cost, with **no stat growth and no
   `evolutions += 1`** (so no `armour_per_evolution`). For a blue slime every evolution is a branch, so a level 5 red slime has the blue slime's stats; the three paths differ by skills and parts only,
   and a branch also shows "none change on this path" in the report. The player flow follows the engine; changing the engine rule would move every digest. Say if a branch should grow like an evolution.
10. **The cat line's deaths were the driver (L4 answer).** The Kitten stage has the other F stages' base stats (hp 27, all stats 10, mp 7) and two skills: `kitten_dash` (a self buff: haste, 1.2x Dexterity, 1 mana)
   and `kitten_claw` (one enemy, 0.9x Dexterity, 1 mana). The F floor foes at pace 0.4 have hit points about 6.7 to 10.8 and attack 1.7 to 2.9, so the Kitten wins by using the claw. The first scripted driver used
   "the first usable ability", which for a Kitten is Dash, every turn: it never attacked. With a driver that prefers damage abilities, the cat survived 2 of 4 seeds to the E rest area (0 of 4 before). Not
   retuned. Still open: the cat line's first evolution needs level 12 (flag 11), and at E the cat wipes 5 of 14 / 4 of 11 fights.
11. **Cat, elemental and serpent evolve late.** Their first evolution is a D-rated stage that needs level 12, 8 bio-mass and an age, so unlike the other four lines they do not evolve at level 5. A player who
   picks them stays an F stage through the E floor and into D (the measured wipe rates above). That may be wanted (an easy to play, hard to grow line) or may want an E-rated first stage; for Daryl.
12. **Daryl's frost to ice (L4).** One part had been missed in T7: `frost_mist` ("Frost mist", an aura of the ooze and elemental pools) is now `ice_mist` ("Ice mist"); the format 11 migration
   rewrites an old world's content and people. No other element "frost" is left in `content/` or `src/` outside the migration's own words (the older docs keep it in history notes and the spell name Permafrost, as EQUIPMENT_G11 3.10 says). A test in `test_evolve.py` now fails on the whole word in `content/*.yaml`.
13. **Left open by L4.** The wake-up report is shown once; the Journal does not keep it (the log line "becomes X" does). The evolve flow does not preview the stat gain of the stage on a same-line
   evolution beyond the summary's "Stats" row. The monster cannot evolve above ground (the surface is not built). A same-line evolution that needs more bio-mass than the monster holds shows the
   shortfall in the Evolve card.
14. **E2 left open or chosen by Thane.** (a) The wounded giant card has a third choice, *Slip away*, that Daryl's list did not have (a card should not be a trap). (b) A pending card blocks every other action in the Depths until it is decided (resting and sleeping stay allowed); a monster that wants to leave a card undecided must still pick the safe choice.
   (c) The surface scouts' human is built at the monster's level (`explore.scouts.level_share`, 1.0), with a swordsman's or pikeman's kit: a monster body may find that hard on C; lowering the share is one config line. (d) The internal `what="hunt"` intent still exists for the old tests, the page uses `explore` and `choose`; the result card is the old hunt result, extended.
   (e) Explore pays less XP per search than the hunts-only L5b table assumed (a quarter of the draws are plain hunts), so fewer monsters reach D at the margins used there (6 of 21 against 10 of 21): that is a balance question for Daryl, not a fault; the odds, levels and rewards are all in `depths.explore`. (f) A pack member recruited at a high level may evolve at once by the standard growth rule; nothing in the card says so.
   (g) The egg hatches on the Depths' day, not the monster's rest: sleeping through the day turn hatches it. A full pack on that day holds it with "waiting" and the main screen says so.

## 6. Build log

- **2026-12-22, L1 and L2 built.** Digests held (see MONSTERS_G12.md style: age `d3d61287fe23bed5`, scripted dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`).
  Files: `dungeon.py`, `model.py`, `combat.py`, `expedition.py`, `wild.py`, `content.py`, `content/dungeons.yaml`, `content/config.yaml` (monsters.player), `monster_player.py` (new), `monsters.py`,
  `agents.py`, `journal.py`, `session.py`, `playerview.py`, `creation.py`, `slots.py`, and the player page (`index.html`, `shell.js`, `core.js`, `screen_start.js`, `screen_class_tree.js`,
  `screen_main.js`, `screen_sheet.js`, `screen_skills.js`, `screen_species.js`, `screen_mutations.js`, `player.css`). Tests: `test_labyrinth_rooms.py` (20), `test_monster_player.py` (34).
- **2026-12-22, L3 built (uncommitted).** `depths.py` and `player/screen_depths.js` new; the rest as in section 4a. Digests held on PyPy and CPython 3.13: age `d3d61287fe23bed5`, dungeon
  `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`. Tests: `test_depths.py` (27) new; three L2 tests in `test_monster_player.py` updated (the monster's menu now has the one Sleep-here row, its goals are the Depths', its needs speak in time units). Found and fixed while playing it:
  `locations.note_met` let a monster below meet the capital's people (a CPU adventurer stopped a rest with "they met ..."); a lost fight in the first scripted runs left the F floor too hard
  (see flag 2: pace 0.4). Screenshots (1280 and 1024): rest area, warden preview, floor run, warden fight, emergence and after.
- **2026-12-22, L4 built (uncommitted).** The Evolve action (section 4b): path, three part picks from the full list, back and change, summary, the bed that makes the day pass, the wake-up
  report; a cross-line branch; save format 11 (reason in 4b). Digests held on PyPy and CPython 3.13 after the last edit: age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD
  `e47470070481e89c`, wild `718c0aad65f30dd0`. Tests: `test_evolve.py` (25) new. `frost_mist` found and renamed `ice_mist`. Screenshots (1280 and 1024, blue slime at level 5 branching to red slime):
  `evolve_main`, `evolve_branch`, `evolve_part1`, `evolve_part3`, `evolve_confirm`, `evolve_wake`, `evolve_after`. The scripted playthrough's numbers are in 4b; the cat line's answer is flag 10.
  Full suite (RUN_SLOW=1, 14 shards, PyPy): 2,772 passed, 1 skipped, 4 failed: the known `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger` (before L4) and three the format bump
  caused, now fixed and re-run green (`test_location_saves` and `test_wild_fights` pinned format 10; `_adopt_depths` assumed the content handed to a migration had `dungeons`, now read with `getattr`).
- **2026-12-22, L5a built (uncommitted, after L4 `6b4e786`).** Rest until the floors refill (section 4c): the button, its rule, the logged `rest_until` payload, the facts for sizing the floors. Digests held on PyPy and CPython 3.13
  (age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`). Tests: `test_rest_refill.py` (8). Screenshots: `refill_fresh|ready|resting|after_1280.png` and `_1024.png`.
  Full suite after the final edits (RUN_SLOW=1, 14 shards, PyPy): 2,783 passed, 2 skipped, 1 failed: the known `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`.
- **2026-12-22, L5b built (uncommitted, after L5a `7b829f2`).** Walk back to any floor reached, and a one-foe Hunt from the rest area (section 4d); the Rest panel's "Unavailable" reasons now sit under their own buttons. Digests held on PyPy and CPython 3.13 after the last edit (age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`). Tests: `test_depths_walk_hunt.py` (14) new; `test_depths.py` and `test_monster_player.py` updated (the goals are floor, warden, hunt). Screenshots (1280 and 1024, `...\Temp\to\l3\shots\`): `floorbar`, `hunt_preview`, `walking`, `walked_back`, `hunt_fight`, `hunt_result`. Full suite after the final edits (RUN_SLOW=1, 14 shards, PyPy): 2,797 passed, 2 skipped, 1 failed: the known `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`. The scripted playthrough with hunts and walking back is in section 4d.
- **2026-12-23, XP-up built (uncommitted, after L5b `fdbe180`).** The punch-up bonus (players only, per member after the split, bio-mass too) and the monster line beside a foe's name (section 4e; MONSTERS_G12.md 3.8). Digests held on PyPy and CPython 3.13 after the last edit (age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`): the first try moved the dungeon digest, because the run record gained an empty `xp_bonus` key, which that digest hashes; the key is now kept only when a bonus was paid. Tests: `test_xp_up.py` (26) new. Screenshots (1280 and 1024, `...\Temp\to\l3\shots\`): `line_vs`, `line_fight`, `line_tip` (1280 and 1024), `hunt_preview_bonus`, `hunt_bonus_outro`, `hunt_bonus_result`, `floor_bonus_outro`, `run_summary_bonus`. Full suite after the final edits (RUN_SLOW=1, 14 shards, PyPy): 2,823 passed, 2 skipped, 1 failed: the known `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`.
- **2026-12-23, E1 built (uncommitted, after XP-up `3f715d9`).** The monster pack (section 4f): members are real line monsters held in `person.depths["pack"]`, never in `world.npcs`; capped by the player's stage rating (F/E 1, D/C 2, B 3, A 4); they fight beside the player on every Depths fight, share experience and bio-mass like a party (the punch-up bonus is the player's own share only), grow by the standard CPU monster rules, die for good, and rest, mend and regain mana with the player. New: `monster_pack.py` (named so because `pack.py` is the inventory Pack window), `player/screen_mpack.js`, `tests/test_monster_pack.py` (30). Changed: `depths.py`, `encounters.py`, `expedition.py`, `cycle.py`, `monsters.py` (`evolve_one`), `activities.py`, `sleeping.py`, `mana.py`, `combat.py`, `succession.py`, `fall.py`, `runsummary.py`, `session.py`, `studio.py`, `content/config.yaml`, the page (`index.html`, `shell.js`, `screen_depths.js`, `screen_fall.js`, `player.css`). No save-format bump (11; an old save loads with an empty pack). The inventory Pack slot is hidden for monsters and the monster Pack slot for humans. `test_menu_states.py` now lists `pack_members` as monster-only. Digests held on PyPy and CPython 3.13: age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`. Full suite (RUN_SLOW=1, 14 shards, PyPy): 2,852 passed, 2 skipped, 3 failed on the first run: the known `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger` and two `test_menu_states` tests (the new window was not marked monster-only), fixed and re-run green (53 passed with `test_monster_pack.py`). Screenshots (1280 and 1024): `pack_main_empty|two`, `pack_window_empty|two|release|rename|renamed|released`, `pack_fight_vs`, `pack_fight`, `pack_hunt_result` in the l3 `shots` directory.
- **2026-12-23, E2 built (uncommitted, after E1 `fab7ff1`).** Hunt becomes Explore (section 4f, E2): the search, the seventeen results with their cards and choices, the temporary-ally raid, carried effects, the clutch's egg, human scouts on C, odds per floor in `depths.explore`. New: `explore.py`, `tests/test_explore.py` (47). Changed: `depths.py`, `encounters.py` (`settle(arena=...)`), `activities.py`, `cycle.py`, `expedition.py`, `session.py`, `content/config.yaml`, the page (`index.html`, `screen_depths.js`, `screen_location.js`, `player.css`); `test_depths_walk_hunt.py` (the page token is now the Explore button). No save-format bump (11). Digests held on PyPy and CPython 3.13 after the last code edit: age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`. Full suite (RUN_SLOW=1, 14 shards, PyPy): 2,901 passed, 2 skipped, 1 failed: the known `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`. The scripted playthrough is in 4f, E2 (reached D 6 of 21 against L5b's 10 of 21). Screenshots (1280 and 1024, `...\Temp\to\l3\shots\`): `explore_preview`, `explore_wounded_giant|baby|den|rival|clutch`, `explore_real_card`, `explore_raid_fight`, `explore_result`, `explore_effects`, `explore_hatch`.
- **2026-12-23, F1 built (uncommitted, after E2 `948c4f1`).** Fleeing in mapped dungeons (section 4g): the one-line cause (`expedition.py`, `can_flee = not sealed and (not mapped or room_seat is None)`), the roll (`combat.flee_chance`, config `combat.flee` base 0.6, 0.02 a point of speed, 0.15 to 0.95), a failed attempt that spends the turn, the fall back to the previous room on a map (the fled room as it was; beaten foes stay beaten, the rest stand again whole), the FLED tag on the map, the Retreat row's chance. New: `tests/test_flee.py` (21). Changed: `combat.py`, `expedition.py`, `maps.py`, `content/config.yaml`, `player/screen_combat.js`, `player/screen_dmap.js`, `docs/COMBAT_FEEL.md`. No save-format bump. Digests hold on PyPy and CPython 3.13 with Daryl's `xp.global_multiplier: 1.3` left in config: the four digest functions (`test_determinism_pypy.py`, `test_determinism_lod.py`) now force the multiplier to 1.0 in the content they run, so tuning the feel of the game never moves the pins (age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`). Daryl's rule added to F1: only a player calls the retreat (no computer member of a side with a player on their feet does). `tests/conftest.py` now runs every test with experience paid at face value (an autouse fixture holds `xp_rules.global_multiplier` at 1.0), so no test's arithmetic depends on the shipped multiplier. Full suite (RUN_SLOW=1, 14 shards, PyPy): 2,922 passed, 2 skipped, 1 failed: the known `test_adventuring::test_a_full_age_with_guilds_and_adventurers_keeps_every_ledger`. (`test_explore`'s preview-text assertion was relaxed: the Explore search text is Daryl's to change.) Screenshots (1280 and 1024, `...\Temp\to\l3\shots\`): `flee_button` (the Retreat row and tooltip showing its chance), `flee_failed` (the log line), `flee_map_after` (the map with the fled room tagged FLED).
- **2026-12-23, B1 built (uncommitted, after N1 `6121178`).** Bio-mass buys extra parts at evolution (section 4h; MONSTERS_G12.md 17): every stage a monster evolves or branches into costs at least 1 (14 stages moved from 0), `monsters.extra_parts` config (E 2, D 4, C 8, B 12, A 20; +50% each), the plan/confirm/report changes in `monster_player.py`, the pick screen's Buy another part, price list, Remove, summary and wake-up report. New: `tests/test_extra_parts.py` (19). Changed: `content/monsters.yaml`, `content/config.yaml`, `monsters.py`, `monster_player.py`, `session.py`, `studio.py`, `player/screen_depths.js`, `player/player.css`, `tests/test_evolve.py`. No save-format bump. Digests held on PyPy (age `d3d61287fe23bed5`, dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `7dadca4e8142b101`). Screenshots (1280 and 1024, `...\Temp\to\l3\shots\`): `b1_buy_affordable`, `b1_buy_options`, `b1_side_list`, `b1_after_remove`, `b1_confirm`, `b1_wake`, `b1_buy_unaffordable`.

- **2026-12-24, T8a built (uncommitted, after B1 `4557097` and the ability text change `444790b`).** The new lines, first part (docs/MONSTERS_G12.md section 18): the Chick and the Grub are two new F starters in "Create a monster", and the Murder pigeon, Dark eagle and Death vulture are a bird line the Evil chicken branches into. The Depths gets two floor themes (the F Yard and the D Pigeon Loft) and the wild table five entries, so the F and D floors' hunts and Explore, and the giants of the E and C floors, meet the new stages. No floor's warden changed. Scripted playthrough: Chick reached D in 1 of 9, Grub in 3 of 9 (the ant larva control 2 of 6, the kitten 0 of 6).

- **2026-12-24, T8b built (uncommitted, after T8a `241a91c`).** The Monkey (a third F starter in "Create a monster") and the two ape lines (docs/MONSTERS_G12.md section 18.2): Armed ape, Slugger primate, the mythic Monkey King (level 80); Gorilla, Kongling, Great Kong and a choice of Thunder, Fire or Ice Kong. Ten wild entries, four floor themes (the Canopy, the Troop, the Hollow, the Ring: F, E, D, C), ten ape parts, five exclusive. Also: a hunt's conclusion listed levels worked out after the experience was already paid (`combat.set_rewards` takes the levels reached).

- **2026-12-24, T8c built (uncommitted, after T8b `33a78a0`).** The dragon line (docs/MONSTERS_G12.md section 18.3): the Adder branches into the Baby dragon (C), then the Dragon (B), the Elder dragon (A) and the mythic Ancient dragon (level 100); a new C floor theme, the Dragon's Nest; four wild entries; two exclusive parts on the Ancient. Also the Great Kong's two exclusive parts (T7 asks one or two on every line's top stage).

- **2026-12-24, S1 built (uncommitted, after T8c `3e73ebb`).** The Adder is easier to reach (docs/MONSTERS_G12.md section 19): a stage may ask a level below its rating's rung (the Adder asks 9, was 12), and a line's first stage may carry `start_stats` (the serpent Hatchling is born with DEX +2, CON +2, STR +1); the serpent stages' scales were re-fitted for the stronger foes.

- **2026-12-29, G14 T42.** A goddess's trial (docs/TRIALS.md) is a one-floor labyrinth run: start, two fights, a camp (her rest), a sealed warden, played through `expedition.run` with `lab["prompts"]` (per-room title, note and option words) and `lab["room_wheres"]`, as instance kind `"trial"`.

- **2026-12-31, B and A floors.** The Depths climb on past C: beating the C warden opens the B floor, and the monster emerges only after the A warden. The floors are `config depths.floors` B (foe level 35, warden at 49) and A (foe level 50, warden at 60; nothing sits above A, so its warden is met ten levels up), and every per-rank table under `depths` carries B and A on the same curve (bio-mass per kill 4.5 and 6.0, as `biomass_above` already paid). The floors' themes are the B and A labyrinth themes the Proving Halls already had, so there is no new monster content. Today the wardens are the Skeleton Lord (B) and the Abomination (A). Explore on B and A is as on C, with no surface scouts; on the A floor a giant or titan is an A stage, because there is no rating above. The emerge text is the last floor's. First-pass numbers, not balanced: done so that the later monster forms can be reached and tested in play.

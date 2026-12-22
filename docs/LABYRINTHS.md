# Labyrinths: the Depths, and a monster that is a player's character

Status: **design approved by Daryl on 2026-12-22 (answers: full list, recommended, unlimited, recommended). L1 and L2 built and committed (`81a1989`); L3 built (uncommitted); L4 not started.**
Builds on `docs/MONSTERS_G12.md` (the monster lines, T6 skills, T7 and T7b body parts, section 3.12 the Proving Halls).

**Word.** A multi-floor, chained dungeon is a **labyrinth** (Daryl, 2026-12-22). There are two: **the Depths** (this document: where a player monster begins) and **the Proving
Halls** (MONSTERS_G12.md 3.12, T14: twelve floors in the capital for levelling and testing). They share the maker of floors (L1 below) and nothing else.

## 1. The design

### 1.1 Create a monster

Character creation gets a second tab beside the human one: **Create a monster**. The player picks any level 1 base stage, which is any of the 7 lines whose first stage is rated F
(`monster_player.starting_lines`): the marrow brood **Larva**, **Spirit** (undead), **Ant larva**, **Blue slime**, the serpent **Hatchling**, **Kitten**, **Spark**. Each card shows
the stage's skills, its body slots, the parts the line can come to grow (grouped by slot, hover for what a part does, exclusive parts marked), and where the line leads (the class tree
widget, read as an evolution tree). Then a name, then the Depths. A monster begins at level 1 on no side (`faction: None`, so the brood's logic never counts it), with no purse, and is
controlled by its player like any character.

### 1.2 The Depths

- **Four floors: F, E, D and C.** Each floor holds a repeatable dungeon of that rank filled with the line monsters of that rank, **no chests**. The theme is rolled per day. Rooms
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
| **L4** | The Evolve action, the part choice, the day's sleep and wake-up report; save format 11 for the Depths' state (old saves load) | not started |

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
   sleeps at 06:00 wakes on a new day with the floor refilled. (g) The scripted driver's failures at the cat line (see flag 2) are not investigated.

## 6. Build log

- **2026-12-22, L1 and L2 built.** Digests held (see MONSTERS_G12.md style: age `d3d61287fe23bed5`, scripted dungeon `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`).
  Files: `dungeon.py`, `model.py`, `combat.py`, `expedition.py`, `wild.py`, `content.py`, `content/dungeons.yaml`, `content/config.yaml` (monsters.player), `monster_player.py` (new), `monsters.py`,
  `agents.py`, `journal.py`, `session.py`, `playerview.py`, `creation.py`, `slots.py`, and the player page (`index.html`, `shell.js`, `core.js`, `screen_start.js`, `screen_class_tree.js`,
  `screen_main.js`, `screen_sheet.js`, `screen_skills.js`, `screen_species.js`, `screen_mutations.js`, `player.css`). Tests: `test_labyrinth_rooms.py` (20), `test_monster_player.py` (34).
- **2026-12-22, L3 built (uncommitted).** `depths.py` and `player/screen_depths.js` new; the rest as in section 4a. Digests held on PyPy and CPython 3.13: age `d3d61287fe23bed5`, dungeon
  `19841776b9375e8e` cleared at 792, LOD `e47470070481e89c`, wild `718c0aad65f30dd0`. Tests: `test_depths.py` (27) new; three L2 tests in `test_monster_player.py` updated (the monster's menu now has the one Sleep-here row, its goals are the Depths', its needs speak in time units). Found and fixed while playing it:
  `locations.note_met` let a monster below meet the capital's people (a CPU adventurer stopped a rest with "they met ..."); a lost fight in the first scripted runs left the F floor too hard
  (see flag 2: pace 0.4). Screenshots (1280 and 1024): rest area, warden preview, floor run, warden fight, emergence and after.

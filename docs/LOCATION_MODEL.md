# Location model: design

Status: design, revised 2026-12-03 to match Daryl's answers (section 13.1). No code has changed. This is milestone G2 of
`docs/GAME_PLAN.md` (workstreams W1 and W2). It also covers what G3, G4 and G10 need from the model, and what the map renderer
(`src/worldgod/topomap.py`) needs from it.

What the revision changed: homes are generic and drawn only on a visit (3.3, 6.7); sites, settlements and places are named from
land features (4.7); there is a Sleep intent beside Wait (6.6); a calendar is a first-class thing (6.8); the inn fee goes to an
innkeeper (6.6); dead player characters are kept for a later resurrection (6.9); the task list is rebuilt (section 12).

Every claim about today's behaviour cites a file and function. Numbers marked "measured" came from short read-only
scripts on PyPy 3.12 against the `demo` seed. Numbers marked "first guess" are proposals to tune.

## 1. Summary

| Question | Decision |
|---|---|
| The ladder | Region, zone, site, place. Region and zone exist. Site and place are new, stored on the world. |
| Where a person is | Fields on `NPC`: `zone`, `site`, `place` (and `region`, kept). `workplace` is a real place. `home` is only a settlement and a home kind (hovel, cottage, townhouse, manor, by social class). A home is never stored: it is drawn while a player visits. |
| `region` | Stays a stored field. Nothing that reads it changes. It is kept equal to `zones[zone].region` and an invariant checks it. |
| Who is authoritative | Controlled people (players): `zone` is the truth and `region` follows it. CPUs: `region` stays the truth until G10, and the pass that places people re-derives `zone`, `site` and `place` from it. So no CPU code path changes before G10. |
| Content | New `content/places.yaml`: place kinds, who works there, hours, services, plans by settlement size, home kinds, land feature rules, syllable lists and name patterns. New `location:` and `calendar:` sections in `config.yaml`. |
| Names | The world build makes named land features (rivers, lakes, hills, mountains, woods, marshes) from the zone terrain, with names from a seeded syllable generator. Places, and any settlement set to `name: auto`, are named from the nearest feature. The authored settlement names of the demo stay. |
| Where people are | A pass on the action clock. Workplace in its hours, at home at night (the virtual home place), the square otherwise. A few actions override it. No random draws, no events. Measured at about 1 ms for 650 people, against about 570 ms for an action tick. |
| Sleep, wait, calendar | Sleep is an intent: at an inn (the fee goes to the innkeeper through the ledger) or at one's own home, until morning. Wait is only a pacing control. A calendar (day count, time of day, room for seasons) lives in `schedule.py` and config, and the page and the balance harness read it. |
| Death | **Changed (permadeath screen, `fall.py`):** `road_death` is gone; every fall of a player's character, on the road too, stops the world for the player's choice (continue the legend: a wheel against the death chance; or fade into history). A dead player character is kept whole, with a record of where it fell, so a later resurrection can restore it. The player can make a new character at once. |
| Travel | The grid of zones, four neighbours. Cost per step from the terrain of both zones, in beats. A trip is state on the person, advanced on every beat. A player's trip is a `move` intent in the input log. Encounters reuse the wild creatures and `combat.fight`. |
| The switch | `location.rules.player` and `location.rules.cpu`: a map from target kind to scope (`region`, `zone`, `site`, `place`). Missing means `region`. Players get `place` at G3. `cpu` stays empty until G10 and is filled one kind at a time. |
| Saves | Format 1 to 2, with a migration that builds features and places from the seed and places everyone. A saved world carries its own `Content`, so the migration must add the new sections to it. |
| Digests | The 30-beat determinism digest must not move at G2 to G9. Any move means the new model leaked into the CPUs. The scripted playtest digests move at G3, on purpose. |

## 2. What exists today

| Fact | Where |
|---|---|
| A person's location is `NPC.region` and nothing finer. | `model.py` `NPC` |
| `NPC.zone` exists, but only wild creatures set it ("the zone a wild monster roams"). | `model.py` `NPC.zone`, `wild.py` `spawn_wild` |
| The map is 20 by 14 zones, ids `z{x}-{y}`. Every zone has a terrain and a `region`. A region owns the zones nearest its centre, so its zones are contiguous (measured, all seven). | `economy.generate`, `config.yaml` `map` |
| A zone marks a settlement (`Zone.settlement` holds the kind) or a dungeon (`Zone.dungeon` holds the id). | `model.py` `Zone`, `content.build_world`, `gods.god_acts`, `dungeon_ops.create_lair` |
| A settlement has a zone, a purse and a governor. It has no buildings. Settlement kinds are `city`, `town` and `village` in the content (`SETTLEMENT_KINDS`), although the `Settlement` comment says city or village. | `model.py` `Settlement`, `content.py` |
| The demo world has 7 regions, 280 zones, 9 settlements (1 city, 3 towns, 5 villages) and 652 people. Only 4 regions have settlements and people. The three brood regions have 5 people between them. One guild exists, in the city. | measured |
| A service provider is found anywhere in the region by a target kind. | `agents._candidate_targets`, `rules.requirements_met` |
| Money and stock are regional: `price`, `customers_coin`, `pay_from_locals`, `region.stock`. | `money.py`, `economy.py` |
| Time: one beat is 5 s real and 6 minutes in game. A day is 240 beats. The action clock is every 12 beats, the slow clock every 240, the strategic every 720. The slow clock is a multiple of the action clock. | `config.yaml` `time.clocks`, `schedule.due_clocks` |
| A beat that runs no action systems takes about 0.8 ms. An action tick takes about 0.57 s on average (max 1.1 s) at 650 to 690 people. | measured, `run_cycle` over 244 beats |
| The player page hard-codes the clock: day = 240 beats, beat 0 = midnight. | `player_page.html` `clockOf` |
| A save is a pickle of the whole `World`, format 1. Loading refuses any other format. | `saves.py` |
| A pickled `World` carries its own `Content` and `settings` (the config dict). | `model.py` `World.content`, `World.settings` |

## 3. The data model

### 3.1 The ladder

| Level | What it is | Stored where | Exists |
|---|---|---|---|
| Region | A faction's land. | `world.regions` | yes |
| Zone | One map tile, with a terrain. | `world.zones` | yes |
| Site | Something on a zone you can enter: a settlement, a dungeon mouth, a landmark. | `world.sites` | new |
| Place | A spot inside a site: smithy, inn, guild hall, temple, market, gate and so on. A home is a place too, but a **virtual** one: it is never stored (3.3, 6.7). | `world.places` | new |
| Feature | A named piece of land (a river, a hill range, a wood). It sits beside the ladder: it names things and is drawn on the map. It is not somewhere a person stands. | `world.features` | new (4.7) |

A zone may hold one settlement and one dungeon, so it can hold two sites. The open country of a zone is "the zone with
no site". A person in open country has `site == ""`.

### 3.2 New dataclasses (`model.py`)

```python
@dataclass
class Site:
    id: str            # "settlement:capital-capital", "dungeon:lair-brood", "landmark:marrow_shrine"
    kind: str          # "settlement" | "dungeon" | "landmark"
    name: str
    zone: str          # the zone it stands on
    ref: str = ""      # the settlement id, the dungeon id, or the temple id it stands for
    size: str = ""     # settlements only: "city" | "town" | "village" (the plan key)
    feature: str = ""  # the id of the nearest named land feature within reach, or "" (4.7); names are drawn from it
    places: list = field(default_factory=list)   # place ids, in a fixed order (see 4.4)

@dataclass
class Place:
    id: str            # "settlement:capital-capital/smithy-1"
    site: str          # the site id
    kind: str          # a key of places.yaml kinds
    name: str          # "The Axis Anvil"; generated at build, never changed

@dataclass
class Feature:         # a named piece of land (4.7)
    id: str            # "river:1": kind and a number in canonical order
    kind: str          # "river" | "lake" | "hills" | "mountains" | "wood" | "marsh"
    name: str          # the bare proper name: "Axis"
    title: str         # how it is shown: "Axis River", "Axis Woods"
    zones: list        # zone ids it covers, sorted
    course: list       # rivers only: zone ids in order along the river, else []
    anchor: str        # the zone where its label goes
    terrain: str       # the zone terrain it was made from ("river", "forest", ...)

@dataclass
class Trip:
    legs: list         # [["walk", place_id, beats], ["exit", "", 0], ["road", zone_id, beats], ["enter", site_id, 0], ...]
    ready: int         # the beat on which legs[0] completes
    dest: dict         # what the player asked for, e.g. {"type": "place", "id": "..."} (for the view and the log)
    started: int       # the beat it began
```

Why a site is a stored thing and not read off the zone mark: a dungeon appears and collapses at run time, a settlement can be
destroyed (`succession._settlement_governors`), and a place id has to stay stable across both. The mark on `Zone` stays as it is,
so `report.map_svg` and `gods._site` keep working.

### 3.3 Fields on existing classes

| Class | Field | Meaning |
|---|---|---|
| `NPC` | `zone: str` (exists) | The zone they stand on. Set for everyone, not only wild creatures. |
| `NPC` | `site: str = ""` | The site they are inside, or `""` in open country or on the road. |
| `NPC` | `place: str = ""` | The place inside that site. Empty exactly when `site` is empty. |
| `NPC` | `home: str = ""` | The **settlement site** they live in (an id like `settlement:capital-capital`), or `""` for people who live nowhere (brood, wild creatures, raiders). **Not a place.** |
| `NPC` | `home_kind: str = ""` | The kind of home: `hovel`, `cottage`, `townhouse` or `manor`, from social class (4.8). Set with `home`. |
| `NPC` | `workplace: str = ""` | Place id where they work, or `""`. |
| `NPC` | `trip: Trip \| None = None` | A journey in progress. Only controlled people get one before G10. |
| `NPC` | `asleep_until: int = -1` | The beat a sleeping person wakes (6.6). `-1` is awake. |
| `NPC` | `met: list \| None = None` | Controlled people only: ids of people they have shared a place with, in order met. `None` means none. The seam W3 (knowledge) builds on. |
| `NPC` | `wild_kind: str = ""` | The `wild.yaml` id of a wild creature. Needed for encounters (section 7.4). |
| `Guild` | `place: str = ""` | Its guild hall. |
| `Temple` | `place: str = ""` | The temple place that stands for it. |
| `World` | `sites: dict`, `places: dict`, `features: dict` | By id. |
| `World` | `graves: dict` | The id of each dead player character to a record of its death (6.9). |
| `World` | `place_index: dict \| None = None` | Derived: place id (home ids included) to the sorted ids of the people there. Never saved. Rebuilt on demand. |

New fields on `NPC` use plain defaults (a string, an int, `None`). A dataclass field with a plain default is a class attribute,
so a person unpickled from an old save still reads it. `field(default_factory=...)` is not, which is why `World.sites`,
`World.places`, `World.features` and `World.graves` need the migration in section 9.

**Homes are virtual.** There is no `Place` for a home. A person who is at home has `site = home` and
`place = "<site id>/home:<person id>"`, a string made by `locations.home_place_id(person)`. It is the same for everyone who is
inside that home, so two people share a place exactly when they have the same string, and every same-place check works unchanged.
When a player is at such an id, `locations.home_view(world, person_id)` builds a `Place`-shaped view on the spot (the home kind's
label and description, the owner's name) and throws it away. Nothing about it is saved. Section 6.7 covers visits.

### 3.4 Who is authoritative for `region`

`.region` appears 161 times across 33 modules (grep of `\.region\b` in `src/worldgod`, which also counts the `region` of gear,
guilds, temples and parties, not only people). People's region is written in exactly two places:
`brood.expand` (`creature.region = rng.choice(targets)`) and the `travel` effect in `rules.apply_effects`
(`actor.region = target_id`). Everything else is a read or a constructor (`NPC(region=...)`, about 20 in `src` and `tests`).

| Option | Verdict |
|---|---|
| Make `region` a property derived from `zone`. | Rejected. It breaks every `NPC(region=...)` constructor, the `region_npcs` index in the decision phase, and unpickling. It also puts a lookup in the hottest reads. |
| Keep `region` stored. Write it only through one function. | Rejected for CPUs before G10: it would touch `brood.expand` and the travel effect for no benefit. |
| **Keep `region` stored. Controlled people: `zone` is the truth. CPUs: `region` is the truth until G10.** | Chosen. |

How it works:

- `locations.set_zone(world, person, zone_id)` is the one writer of `zone`. It also writes `region = zones[zone].region`
  and clears `site` and `place`. Controlled people only move through it (moves, trips, the `travel` effect).
- The pass that places people (section 6) runs for CPUs and notices when `person.region != zones[person.zone].region`. That
  means something moved them by the old path. It re-homes them inside the new region. So `brood.expand` and `travel_trade`
  need no change in G2.
- At G10 the two old writers call `set_zone`, and the pass stops re-deriving. That is a two-line change in each.

What reads `region`, and whether it changes:

| Reader | What it does with `region` | Changes? |
|---|---|---|
| `World.people_in`, `cycle._npc_intents` `region_npcs` | The index of who is in each region, for the decision phase. | No |
| `agents._candidate_targets`, `rules.requirements_met` | The "in region" target rule. | No until the switch is on (section 8) |
| `money` (`humans_with_coin`, `pay_from_locals`, `levy`, `price`), `economy` (`famine`, `region_yield_bonus`) | Customers, taxes, food. | No. Money stays regional. |
| `population`, `brood`, `recruitment`, `raids`, `wild` | Births, hatching, arrivals, hunters. | No. They gain a placement call (6.4). |
| `succession`, `treasury`, `adventuring`, `gods`, `defence`, `factions`, `sandbox` | Heirs, rent and food, guild rosters, dungeon reach, garrisons. | No |
| `report.py` | Reads region of temples, zones, gear, echoes and guilds. Not NPCs. | No |
| `session.py`, `playerchar.py`, `dungeon_choices.py` | The page's character panel, log off in a town, dungeon `known`, companions. | Yes, at G3 (sections 7 and 8) |
| Tests | `tests/standins.py` and four test files (enchantment, enhancement, enhancement_crafters, dungeon_choices) assign `.region` directly. | No. CPUs, so the pass tolerates it. |

I read every call site in `src/worldgod`. I did not run the suite.

## 4. Content

### 4.1 Files

| File | Change |
|---|---|
| `content/places.yaml` and `content_staging/places.yaml` | New. Place kinds, services, plans, weights, home kinds (4.2), land features, syllables and name patterns (4.7). |
| `content/config.yaml` | New `location:` section (4.5) and `calendar:` section (6.8). |
| `content/world.yaml` | Optional `site:` on an NPC (a settlement id in the NPC's region). Used for the eight `service`-tagged people and the governors, so the slice layout is fixed. A settlement may set `name: auto` to take a name from its nearest feature (4.7). The demo keeps its authored names. |
| `content/actions.yaml` | Optional `venue:` on about 30 actions (section 6.3). |
| `content.py` | `FILES` gains `places.yaml`. It is optional on load (a content folder without it has the model switched off). `Content.places` holds the parsed file. |

`FILES` is read by `content.load_content`, `studio.py` (two places) and asserted exactly by `tests/test_tooling.py`. The loader
must skip a missing optional file. The studio loops must do the same. The test's expected set gains `places.yaml`.

### 4.2 `places.yaml`

```yaml
# Place kinds, who works there, when, and which services they offer.
kinds:
  smithy:
    label: Smithy
    staff: {classes_from: gear.enhancement.crafters}   # a config path, so there is one list
    hours: [8, 18]                                      # open from 08:00 to 18:00; [0, 24] is always open
    services: [enhance_gear]
    per_staff: 2                                        # one place for every 2 staff, at least the plan's number
    names:                                              # {feature} is the site's nearest feature name (4.7)
      with_feature: ["{feature} Forge", "{feature} Anvil", "The {feature} Smithy"]
      plain: ["{adjective} {noun}"]                     # used when the site has no feature
      adjective: [Ironhand, Redhot, Bent, Hollow, Grey]
      noun: [Smithy, Forge, Anvil]
  workshop:
    label: Workshop
    staff: {classes_from: gear.enchantment.enchanters, archetypes: [tailor, artificer]}
    hours: [8, 18]
    services: [enchant_gear]
  inn:
    label: Inn
    staff: {archetypes: [innkeeper]}
    hours: [0, 24]                                      # open to guests all day and night
    shift: [10, 24]                                     # when the keeper stands there (default: the same as hours)
    services: [sleep_at_inn, log_off]
    lodging: true                                       # a place where a person can sleep (6.6)
  # ... also: infirmary, temple, hall, barracks, guild_hall, trainer_hall, market
  gate:     {label: Gate,      hours: [0, 24], staff: {}}
  square:   {label: Square,    hours: [0, 24], staff: {}}
  outskirts:{label: Fields,    hours: [7, 17], staff: {archetypes: [farmer, hunter, miner]}}
  mouth:    {label: Dungeon mouth, hours: [0, 24], staff: {}}             # the one place of a dungeon site

homes:             # generic homes, one kind per social class. They are never stored (3.3); a visit draws one.
  kinds:
    hovel:     {rank: 0, label: Hovel,     description: "One smoky room, a straw bed and a few tools by the door."}
    cottage:   {rank: 1, label: Cottage,   description: "Two rooms, a hearth and a table that has seen use."}
    townhouse: {rank: 2, label: Townhouse, description: "Narrow and tall, with a shop room below and the family above."}
    manor:     {rank: 3, label: Manor,     description: "A hall, a stair, servants' doors and a long table laid for guests."}
  by_class:        # first match wins; caste and tier come from classes.yaml
    - {caste: noble,   tier: [epic],              kind: manor}
    - {caste: noble,                              kind: townhouse}
    - {caste: laborer, tier: [epic],              kind: townhouse}
    - {caste: laborer, tier: [advanced],          kind: cottage}      # farmers, smiths, innkeepers, healers
    - {caste: combat,                             kind: cottage}
    - {                                           kind: hovel}        # villagers, and anyone else
  rich_base_wealth: 50   # a person whose base_wealth is at least this lives one kind up (a manor stays a manor)

services:          # a service is a conversation with a person in a place; it runs an existing action
  enhance_gear:  {action: commission_enhance, provider_kind: smith_in_region}
  enchant_gear:  {action: commission_enchant, provider_kind: enchanter_in_region}
  teach_class:   {action: train_with,         provider_kind: trainer_in_region}
  sleep_at_inn:  {action: null, fee_to: keeper}      # an intent, not an action; the fee goes to the inn's keeper (6.6)
  # guild services are not actions today (adventuring.py); they are listed with action: null (section 5)

plans:             # the baseline places of a settlement, by size (counts). There are no homes: they are virtual.
  village: {gate: 1, square: 1, outskirts: 1, market: 1, inn: 1, hall: 1}
  town:    {gate: 1, square: 1, outskirts: 1, market: 1, inn: 1, hall: 1, smithy: 1, workshop: 1,
            infirmary: 1, temple: 1, barracks: 1}
  city:    {gate: 1, square: 1, outskirts: 1, market: 2, inn: 3, hall: 1, smithy: 2, workshop: 2,
            infirmary: 1, temple: 2, barracks: 2, guild_hall: 1, trainer_hall: 1}
weights: {city: 6, town: 3, village: 1}     # how likely a person's home is in each settlement of their region

features: {}       # land feature rules, syllables and name patterns: see 4.7
```

Staff selectors. A kind's staff is everyone who matches any entry. Keys:

| Key | Matches |
|---|---|
| `classes` | `person.cls` in the list. |
| `classes_from` | `person.cls` in a list found at a config path. It keeps `gear.can_enhance` and `gear.can_enchant` as the one source. |
| `archetypes` | `person.archetype` in the list. |
| `tags` | A tag on the person (`trainer`, `adventurer`, `noble`). |
| `faction_role` | The faction is the one config calls `factions.roles.<value>` (`realm`). |

`hours` is when a place is open to visitors. `shift` is when its staff stand there; it defaults to `hours`. A smith's shift and the
smithy's hours are the same. An inn is open all night, but its keeper is on shift from 10 to 24 and at home after that.

First matching kind in file order wins, so put the specific kinds first. Role cannot be read from the archetype alone: in the demo
world, 6 priests are archetype `villager` and one innkeeper class has archetype `merchant` (measured). So class comes first,
archetype is the fallback.

### 4.3 How a settlement gets places at world build

Two calls, in this order, both in `content.build_world`:

- `features.build_features(world, content)` straight after `generate_map(world, content)` and **before the settlements loop**,
  so a settlement set to `name: auto` can take a name from its feature (4.7).
- `places.build_places(world, content)` at the end, after retirees and the lair, so every starting person exists.

Steps of `build_places`:

1. **Sites.** One site per settlement, `settlement:<id>`, on its zone. One site per open dungeon, `dungeon:<id>`, with one `mouth`
   place. One `landmark:<temple id>` for each temple in a region with no settlement (the demo has `marrow_shrine`). Each site gets
   `Site.feature`: the nearest named feature within `features.reach` zones (4.7), or `""`.
2. **Homes.** Each person in a region with settlements gets `home`, a settlement site of their region, and `home_kind` (4.8).
   A person with an explicit `site:` in `world.yaml` keeps it. A governor goes to the settlement they govern. Everyone else is drawn
   from the region's settlements by `weights`, from a stream keyed `f"{seed}:home:{person.id}"`. A region with no settlements puts
   its people in the open country of its seat zone (the zone at `Region.centre`; the validator checks it belongs to the region), and
   they have no `home`. **No home place is made.**
3. **Plan.** Each settlement gets the places in `plans[size]`.
4. **Staff.** For each person with a workplace kind, count the staff of that kind per site. Add places until
   `ceil(staff / per_staff)` is met, never below the plan. So a village that happens to hold a smith gets a smithy, and every
   smith has one.
5. **Names.** `random.Random(f"{seed}:places:{site.id}")`. A kind's `names.with_feature` patterns are used when the site has a
   feature, with `{feature}` replaced by the feature's bare name ("The Axis Anvil"); otherwise the `plain` patterns draw an adjective
   and a noun. Names are unique inside a site. On a clash the draw repeats; after 20 tries a numeral is added ("The Bent Nail II").
6. **Assignment.** A person's `workplace` is the place of their kind in their site with the fewest staff so far, ties by place id. Staff
   are taken in id order, so it is deterministic.
7. **Links.** `Guild.place` is the city's guild hall. `Temple.place` is a temple place in the settlement `treasury.settlement_in`
   picks for the region (the city first), or the landmark.

Size, using the plan above and the demo's people (a first guess, not run): the city about 20 places, each of the 3 towns about 11,
each of the 5 villages about 6. About 85 places in all, plus any the staff rule adds. Daryl said "about 100 sounds right"; this is
that, without the homes that the first draft counted.

A new person after build (a birth, a recruit, a hatchling, a raider) is placed by the same rules. Section 6.4 says where.

### 4.4 Order is part of the contract

`Site.places` is a list in a fixed order: the plan's order, then added places by kind then number. Ids are
`<site>/<kind>-<n>`, numbered from 1 within the site. Nothing is ever renumbered. A place that closes stays in the dict, marked by
having no staff. That keeps ids stable in saves and in the input log.

### 4.5 `config.yaml`: `location:`

```yaml
location:
  enabled: true
  strict: true                 # invariants flag a person who is placed wrongly
  arrival: square              # where a new player character appears
  sleep: [22, 6]               # CPU people are at home between these hours
  wake_hour: 6                 # a sleeper wakes at the first beat of this hour
  inn: {fee: 1.0}              # coin a night's lodging costs, paid to the inn's keeper (6.6); first guess = guild.inn_cost
  visit: {extra_walk_beats: 1} # walking to someone's door, on top of the site's walk cost
  travel:
    beats_per_zone:            # first guess: 10 beats is one in-game hour
      {plains: 10, river: 15, forest: 15, hills: 20, marsh: 25, mountains: 30}
    walk_beats: {village: 1, town: 2, city: 3}     # place to place, and to or from the gate
  encounter:
    chance: {near: 0.05, mid: 0.12, far: 0.25}     # per step into a zone with no settlement, first guess
    road_death: false          # through G3 (Daryl); player death comes later, with resurrection (6.9)
  rules:
    player: {}                 # filled at G3 (section 8)
    cpu: {}                    # filled at G10, one kind at a time
```

`start_hour` is gone from `location:`. It is `calendar.start_hour` (6.8), default 0, and low priority: players join a world that
has already been simulated, so the beat they start on is rarely 0.

If `places.yaml` is absent or `location.enabled` is false, the whole model is dormant: no sites, no placing, no checks. Tests with
small hand-made content keep working.

### 4.6 Validation (`places.places_problems(content)`, called from `content.validate_content`)

Errors are collected together, like the rest of `validate_content`.

| # | Check |
|---|---|
| 1 | Unknown keys anywhere in `places.yaml` and `location:` are errors (a typo must not be silent). |
| 2 | `gate` and `square` exist, and every plan has each at least once. `mouth` exists. No kind named `homes` exists and no plan lists one (homes are virtual). |
| 3 | Every kind has `label` and `hours` with `0 <= from < to <= 24`. |
| 4 | Every class, archetype and tag a staff selector names exists. `classes_from` resolves to a list of real classes. |
| 5 | Every kind named in a plan, `venue` or service exists. Plan counts are whole numbers, 0 or more. |
| 6 | Every service names an action that exists (or `action: null`), and a `provider_kind` that is a person kind in `TARGET_KINDS`. |
| 7 | **Coverage:** every person-provider target kind used by an action (`smith_in_region`, `enchanter_in_region`, `trainer_in_region`) has a service, and some place kind offers it. A new provider kind cannot be added without a place. |
| 8 | **Drift:** the classes of the kinds that offer `enhance_gear` and `enchant_gear` equal `gear.enhancement.crafters` and `gear.enchantment.enchanters`. |
| 9 | Every `venue` on an action is a place kind or one of `target`, `work`, `away`. |
| 10 | `weights` has a key for every settlement kind in `config.settlements`. |
| 11 | Every name list can make at least 20 distinct names (adjectives times nouns) for kinds a plan repeats. |
| 12 | `world.yaml` `site:` names a settlement that exists in that NPC's own region. Every region's seat zone exists and belongs to it. |
| 13 | Every terrain in `config.terrain` has a travel cost of 1 or more. Every settlement kind has `walk_beats`. Every band has an encounter chance in 0 to 1. |
| 14 | `location.rules.*` keys are target kinds or `venue`, and values are `region`, `zone`, `site` or `place`. |
| 15 | `time.clocks.slow_every` is a multiple of `action_every`, and `strategic_every` of `slow_every`. The placed-everyone check relies on it. Today it holds (12, 240, 720) and nothing checks it. |
| 16 | **Homes:** every home kind has `rank`, `label` and `description`; ranks are 0, 1, 2, ... without a gap; `by_class` ends with a rule that has no condition; every `kind` it names exists; every caste and tier it names exists in `classes.yaml`. |
| 17 | **Features:** every feature kind has a terrain that exists in `config.terrain`, a minimum size of 1 or more, and at least one title pattern; `reach` and `link_gap` are whole numbers 0 or more. |
| 18 | **Syllables:** every list is non-empty; the lists can make at least 500 distinct names (so 40 features never run out of names); no generated name may equal an entry of `avoid`; each pattern in `names`, `settlement_names` and `titles` uses only known tokens (`{name}`, `{feature}`, `{adjective}`, `{noun}`). |
| 19 | **Settlement names:** a `name: auto` settlement needs `settlement_names` patterns for every feature kind and a `plain` fallback. |
| 20 | **Calendar:** `calendar` keys are known; `phases` cover the 24 hours with no gap or overlap; `seasons` is a list that is empty or tiles `year_days` exactly. |

Not a check, on purpose: that a region's declared `neighbors` match the zone grid. They disagree today (section 13, question 9),
and fixing them moves CPU behaviour.

### 4.7 Land features and names

**What exists.** `river` is a zone **terrain** (`config.yaml` `terrain`, `economy.generate`), not a thing with a course. Terrain is
drawn zone by zone from weights, so the patches are scattered. Measured on four seeds, the river-terrain patches (four-neighbour
components) number 19 to 23 per seed, and the biggest is 3 to 5 zones. There are no courses. `topomap.py` draws every river zone as
water, because its height for `river` (0.12) is under `WATER_LEVEL` (0.28), so rivers show as separate pools.

**The rule.** Terrain is not changed. It decides yields, stock and famine, so changing it would move every digest and the balance.
Features are **derived from** the terrain, at world build, from the zones and the seed. A later "map v2" that generates connected
rivers first and sets terrain from them is a separate decision (question 13.2.1). The `Feature` data below would not change.

**Kinds** (first guesses; counts measured with these numbers on four seeds):

| Terrain | Feature kind | Min zones | How |
|---|---|---|---|
| `river` | `river` | 2 | Patches within `link_gap` (3) zone steps of each other are one river. Zones between them join the course. |
| `river` | `lake` | 4 | A linked group that is compact (every zone has two or more neighbours in the group) is a lake and has no course. Not measured. |
| `hills` | `hills` | 3 | A four-neighbour component. |
| `mountains` | `mountains` | 2 | A four-neighbour component. |
| `forest` | `wood` | 4 | A four-neighbour component. |
| `marsh` | `marsh` | 2 | A four-neighbour component. |
| `plains` | none | | Plains are the ground between features. |

Measured with these rules (rivers only, no lakes): the demo seed gets 23 named features (5 rivers, 4 hills, 5 mountains, 6 woods,
3 marshes), `alpha` 25, `beta` 27, `gamma` 28. In all four, all 9 settlements stand within 4 zones of a named feature. A bigger
`link_gap` makes fewer, longer rivers (one `alpha` river links 22 zones at gap 3). A smaller one makes more, shorter ones.

**The river course.** Join the patches of a river with the shortest zone paths between them (ties by zone id). Take the longest
shortest path through the joined set (two sweeps, ties by zone id). That ordered list of zone ids is `Feature.course`. Joining zones
keep their own terrain. They are in `course` and not in `zones`. The course has no flow direction: it is listed from the end
with the smaller `(y, x)` to the other.

**Naming.** `names.make_name(rng, syllables)` builds a proper name from original syllable lists in `places.yaml`:

```yaml
features:
  reach: 4                 # a site takes its name from a feature at most this many zone steps away
  link_gap: 3
  kinds:
    river:     {terrain: river,     min: 2, titles: ["{name} River", "River {name}"]}
    lake:      {terrain: river,     min: 4, titles: ["Lake {name}", "{name}mere"]}
    hills:     {terrain: hills,     min: 3, titles: ["{name} Hills", "{name} Downs"]}
    mountains: {terrain: mountains, min: 2, titles: ["{name} Peaks", "The {name} Mountains"]}
    wood:      {terrain: forest,    min: 4, titles: ["{name} Wood", "{name} Forest"]}
    marsh:     {terrain: marsh,     min: 2, titles: ["{name} Fen", "{name} Marsh"]}
  syllables:               # original lists; no real-world or franchise names; a designer edits them
    onset:   [b, br, d, dr, f, g, gl, h, k, l, m, n, r, s, st, t, th, v, w, z]
    nucleus: [a, e, i, o, u, ai, ea, ou]
    coda:    [l, n, r, s, th, nd, rn, rk, x, m]
    ending:  [a, an, ar, el, en, is, on, or, um, ys]
  avoid: []                # names that must never come out (a designer fills this from review)
  settlement_names:        # for a settlement set to `name: auto`; {name} is the feature's bare name
    river:     ["{name}", "{name} Town", "{name}ford", "{name}bridge", "{name}mouth"]
    lake:      ["{name}mere", "{name} Shore", "{name}side"]
    hills:     ["{name}hill", "{name} Down"]
    mountains: ["{name}pass", "{name} Gap"]
    wood:      ["{name}wood", "{name} Green"]
    marsh:     ["{name}fen", "{name} Reach"]
    plain:     ["{name}", "{name} Hold"]        # no feature in reach: a name of its own
```

- A name is 2 or 3 syllables (onset, nucleus, optional coda, then an ending), 4 to 9 letters, with no letter three times in a row.
- Each feature has its own stream, `random.Random(f"{seed}:feature:{feature.id}")`. A name already used by another feature, a region,
  a settlement or `avoid` is redrawn with a salt, up to 50 times, then the build fails with a clear message.
- Features are numbered `kind:1`, `kind:2`, ... after sorting by `(kind, first zone id)`. That order, not the order of discovery,
  makes the ids. A new kind added later cannot reshuffle the old ones.
- A suffix is joined with `names.join(name, suffix)`, which drops a doubled letter at the join ("Axis" + "ford" is "Axisford";
  "Axis" + "stead" is "Axistead", not "Axisstead").
- A **site's feature** is the nearest feature to its zone, measured to the nearest zone of the feature (course zones count), within
  `reach`. Ties: smaller distance, then water before land (river, lake, hills, mountains, wood, marsh), then id.
- A settlement set to `name: auto` draws a pattern for its feature's kind from `settlement_names`, keyed
  `f"{seed}:settlement:{region id}:{n}"`. If the name is taken, it tries another pattern, then `Upper`/`Lower` by `y`.
- **Places** use `{feature}` in their `names.with_feature` patterns. A shrine landmark is "The {feature} Shrine".
- **Authored names stay.** The demo's settlements (Capital, Ashford, Lowmere and the rest) keep their names. They are in event text
  and in tests, so renaming them would move the 30-beat digest. A designer can switch the demo to `auto` later, and re-record on
  purpose. Regions and factions are never auto-named.
- All of this happens once, at build. It uses no shared stream. A v1 save gets the same features as a fresh build of its seed.

**What the map renderer needs** (`src/worldgod/topomap.py`, by Atlas). It reads `world.zones`, `world.settlements`,
`world.dungeons` and `world.regions` today. It should also read `world.features` through `getattr(world, "features", {})`, so an
old world without it draws as it does now.

| Field | What the renderer does with it |
|---|---|
| `Feature.course` (rivers) | Draw a line through the zone centres, smoothed by the renderer's own `chaikin` and `simplify`. It links the separate river pools. Zones that are only in the course keep their land colour; the line is all that shows. |
| `Feature.zones` | The extent of a wood, marsh or hill range: for hatching, and for a label that fits inside it. |
| `Feature.anchor` | Where the label goes. Rivers: the middle zone of the course. Others: the zone of the feature nearest its centroid, ties by zone id. |
| `Feature.title`, `kind` | The label text, and a style by kind (a style table with a fallback for an unknown kind, as `TERRAIN` has). |
| Fog | Draw a feature's label only when its anchor zone is in `known`. A feature with no known zone is not drawn at all. |
| Palette | Use `label_dim` for feature labels, so settlements and dungeons stay the loudest. The AA contrast test applies. |

The renderer needs no import from the engine: the data is plain fields. The engine promises: ids and order are stable for a seed;
`zones` and `course` are sorted or ordered as above; every zone id exists. `tests/test_topomap.py` can build a world and call
`features.build_features`, or use a hand-made `Feature` list.

### 4.8 Home kinds

A person's `home_kind` comes from `locations.home_kind_of(person, content)`: the first `homes.by_class` rule that matches the
caste and tier of their class (`classes.yaml`), lifted one step if `base_wealth >= rich_base_wealth`. It uses class and `base_wealth`
only, both stable, so a home does not change as a purse rises and falls. The positions pass re-derives it each action tick, so a
change of class changes the home kind.

For the demo world (computed, 647 people with a class caste): 348 live in a cottage, 242 in a hovel, 54 in a townhouse, 3 in a
manor. `base_wealth` is 0 or 1 for everyone, so the wealth lift does nothing yet. The brood have no caste and no home.

## 5. Services

A service is a person at a place doing an existing action. The rule for the player (G3 on) is: the provider must be at a place
whose kind offers the service, that place must be open, and the player must be there too.

### 5.1 Target kinds that name a provider or a place

Source: `agents._candidate_targets` and `rules.requirements_met`. There are 13 kinds in `content.TARGET_KINDS`. 12 are handled.

| Target kind | Actions that use it | Provider today | Place kind | Service | Flag |
|---|---|---|---|---|---|
| `smith_in_region` | `commission_enhance` | Anyone whose class is in `gear.enhancement.crafters` (`gear.can_enhance`) | `smithy` | `enhance_gear` | Fits. |
| `gear_in_custody` | `enhance` (smith's own), `enchant` (enchanter's own) | The crafter, on their own action tick | the crafter's workplace | none (it finishes a commission) | The gear goes straight back to its owner wherever the owner is (`apply_effects` `enhance`: `item.custody = None`). There is no "collect at the smithy". |
| `enchanter_in_region` | `commission_enchant` | Class in `gear.enchantment.enchanters` (`gear.can_enchant`) | `workshop` | `enchant_gear` | **No enchanter exists at the start** (the demo has no `enchanter` class person). The service has no provider until someone trains into it. |
| `trainer_in_region` | `train_with` | Any other person in the region. The learner becomes the **trainer's class**. | The trainer's workplace | `teach_class` | Does not fit as a role. Anyone of class X is a teacher of X. Tag `trainer` people (the 5 retired masters) go to `trainer_hall`. Other teachers teach where they work. |
| `commoner_in_region` | `recruit_commoner` | The actor recruits; the target is a commoner (faction none, class villager) in the actor's own land | `square` | none | Does not fit "hire a companion". It turns a villager into militia on a faction's treasury (`treasury_pay`). A player who wants to hire help needs a different action. |
| `noble_in_region` | `proclaim_heir` | A king or queen names a noble | `hall` | none | Court action. Not a player service. |
| `npc_in_region` | `steal` | Anyone unprotected with coin | the target's place | none | Fits as a same-place rule. |
| `human_in_region`, `hostile_in_region` | 149 skill abilities (`ability_hit`), `holy_hunt`, `inquisition`, `repel_raiders` (152 in all) | The target | the target's place | none | Fits. Co-location means two people at one place. |
| `rival_temple` | `desecrate_temple` | A `Temple` in this region or a neighbour | `temple` | none | Reach is one region. The place rule makes it "be at that temple". |
| `adjacent_region` | `travel_trade` | The neighbouring region | `market` | none | Players do not use it. They travel. |
| `adjacent_enemy_region` | `spread`, battles | A region | none | none | Strategic. Stays region level for good. |
| `gear_in_region` | none | | | | **Dead.** It is in `TARGET_KINDS` but `_candidate_targets` raises on it. No action uses it. |
| (a person at home) | none yet. A player's `move` to a known person's home (6.7). | The owner of the home | the virtual `home` place of that person | `visit_home` | New. Not an action: a move. The owner must be at home when the player arrives. |

### 5.2 Actions with no target that are tied to a place

242 actions in all: 163 have a target (152 + 1 + 1 + 1 + 1 + 2 + 1 + 1 + 1 + 1 + 1), 79 do not. Counted from `content.actions`.

| Group | Count | Examples | Venue | Notes |
|---|---|---|---|---|
| Recipes (made from `recipes.yaml`) | 33 | `craft_weapon`, `craft_robe`, `brew_healing_potion`, `make_camp_kit` | `work`: smithy (20 blacksmith recipes), workshop (8 artificer, 4 tailor), infirmary (1 healer) | Output lies on the ground in the region (`gear.forge`). Stays regional. |
| Terrain work | 4 | `farm_fields`, `mine_ore`, `hunt_game`, `fish_river` | `outskirts` | The terrain test (`requires.terrain`) reads the **region's** zones. It stays regional. |
| Markets | 8 | `trade_grain`, `trade_iron`, `sell_held`, `peddle_goods`, `buy_supplies`, `sell_weapons`, `buy_essence`, `smuggle_contraband` | `market` | `trade_*`, `earn` and `sell_gear` draw on regional customers and stock. Only the actor's position changes. |
| Craftsman's stock | 1 | `craft_stock` | `work` | |
| Governing | 8 | `collect_taxes`, `crown_tithe`, `garrison_tax`, `call_the_levy`, `press_gangs`, `improve_settlement`, `consolidate_rule`, `keep_order` | `hall` | `improve_settlement` needs the governor and the purse (`requires.settlement_purse`). The town hall is the governor's workplace. |
| Guarding | 3 | `patrol`, `fortify`, `arm_up` | `gate` (patrol, fortify), `barracks` (arm_up) | |
| Knowledge and consulting | 8 | `research`, `forbidden_research`, `scribe_archive`, `transmute_knowledge`, `consult_for_coin`, `repair_for_coin`, `bolster_order`, `unleash_chaos` | `work` | |
| Crime and brood | 11 | `extort`, `plunder`, `ambush_travellers`, `ambush_caravan`, `nest`, `hatch_brood`, `muster`, `build_network`, `recruit_deserters`, `lay_low`, `lie_low` | none (the default pass) | Brood and bandit actions have no place. They stay zone level. |
| Faith | 1 | `raise_temple` | `hall` of the site, creates a temple place (see 6.4) | |
| Care | 2 | `brew_ale`, `tend_sick` | `inn`, `infirmary` | |

The counts sum to 79 (33 + 4 + 8 + 1 + 8 + 3 + 8 + 11 + 1 + 2). A script checked that every untargeted action falls in exactly one
group. The grouping is mine, not a field in the content.

### 5.3 Services that have no action today

These are the services GAME_PLAN names that the engine cannot run yet.

| Service | State | What exists |
|---|---|---|
| Commission a new item ("a sword") | **No path for a controlled character.** `cycle._deliver` and `cycle._collect` work only with the legacy `Player` objects in `world.players`. `craft_*` makes ground gear for nobody. `commission_enhance` upgrades gear the client already owns. | **Decided by default** (Daryl did not answer): the first smithy service is **enhance**. "Make to order" is a separate feature with its own design. Task T13 adds the pickup step that makes "come back later and collect" real. |
| Sleep at an inn or at home | Only the guild's rest exists (`adventuring.rest_at_guild`: pays the guild `guild.inn_cost`, full hit points and mana). It runs for every adventurer in the roster on the action tick, not on request. | **Decided: the fee goes to the innkeeper.** A new `sleep` intent (6.6) does it for a player. The CPU adventurers' rest keeps paying the guild until G10, because moving that coin moves the digest and the guild's purse (open problem 0d). |
| Guild: enlist, train, sell loot | Exist as functions in `adventuring.py`, not as actions. They run by themselves. | A player needs actions that call them at the guild hall. |
| Healer ("be healed") | None. `tend_sick` is the healer earning coin. Hit points recover 10% a tick (`combat.recover_wounds`). | Needs a new action. |
| Pray, take a contract, hire a companion | None. | New content and rules. |
| Buy a named item from a merchant | None. `trade_*` moves goods between the region's stock and the trader's inventory at fixed items. | |

## 6. Where people are

### 6.1 The rule

A pass runs on the action clock. It sets `zone`, `site` and `place` for every CPU person. In order:

| Step | Condition | Result |
|---|---|---|
| 1 | Controlled people, wild creatures and people on a trip. | Skipped. They move only through `set_zone` or their own moves. |
| 2 | `person.region` differs from the region of `person.zone`. | Re-home them in the new region: `home` is drawn again, as in build step 2. |
| 3 | `home_kind` differs from `home_kind_of(person)`, or `workplace` differs from the workplace their class now gives. | Update it. This is how a class change, a recruit or a defection takes effect. No hook is needed. |
| 4 | The person has a `workplace` and the hour is inside the kind's `shift`. | At the workplace. |
| 5 | The person has a `home` and the hour is inside `location.sleep`. | **At home**: `site = home`, `place = home_place_id(person)`. The status is "at home". Nothing is stored for it. |
| 6 | The person is an adventurer and it is evening (18 to 22). | At the first `inn` of their site. |
| 7 | Otherwise, and for a person with no `home` in a site. | At the `square` of their site (the first inn if the site has no square). |
| 8 | Their site is `""` (a region with no settlement). | In the open country of their zone. No place. |

Then, after the actions of the tick have been applied, a second light pass moves anyone whose chosen action has a venue (6.3).

### 6.2 Which clock

The action clock (every 12 beats, 1.2 in-game hours). The pass runs twice in an action tick: before people decide (so they are where
the clock says), and after the actions apply (venue overrides). Positions hold until the next action tick. So a shop opens at the
first tick after its hour. That is later than the stated hour by up to 72 minutes of game time. Every person's own shift is
the kind's shift, so the whole town opens together.

The hour comes from the calendar (6.8): `schedule.calendar(world, content).hour`. The page must read the time from the API and not
work it out itself (`player_page.html` `clockOf` does today).

### 6.3 Venue overrides

An action may have `venue:`. Values: a place kind, or `work` (the workplace), `target` (where the target is), `away` (leaves the
site for the zone). The pass applies it to a person who acted this tick. The default, with no `venue`, is the schedule. For an action
with a person target and no `venue`, the default is `target`. This only matters when the same-place rule is on for CPUs (G10), and it
is how a CPU ends up at the smithy when it commissions an enhancement.

First guess for the tagged actions:

| Venue | Actions |
|---|---|
| `outskirts` | `farm_fields`, `mine_ore`, `hunt_game`, `fish_river` |
| `market` | `trade_grain`, `trade_iron`, `sell_held`, `peddle_goods`, `buy_supplies`, `sell_weapons`, `buy_essence` |
| `gate` | `patrol`, `fortify` |
| `barracks` | `arm_up` |
| `hall` | `collect_taxes`, `crown_tithe`, `garrison_tax`, `call_the_levy`, `improve_settlement`, `proclaim_heir`, `keep_order` |
| `target` | `commission_enhance`, `commission_enchant`, `train_with`, `recruit_commoner`, `steal`, the 152 `hostile_in_region` actions |
| `away` | `travel_trade` (arrives at the market of the next region), `spread` |

### 6.4 People who appear or change

| Event | Where it happens | What it needs |
|---|---|---|
| Born, recruited, hatched, raiders spawned, wild creature spawned | `population.new_commoner`, `recruitment.new_adventurer`, `brood.new_hatchling`, `raids.spawn_and_expire`, `wild.spawn_wild` | Nothing at the call. They stay unplaced until the next pass, which runs before the end of the same beat. Wild creatures already set `zone`; they also set `wild_kind`. Raiders (off today: `raids.chance: 0.0`) are placed at the gate of the settlement they strike. |
| A player's character is made | `creation.make_into`, `session.create_character` | **Placed at once** at `location.arrival` in the region's settlement, so the first view works. |
| Class change, recruit into a faction, enlist, defect | `progression.change_class`, `rules` `recruit_commoner`, `adventuring.enlist`, `treasury._defect` | Nothing. The pass compares the desired workplace with the stored one every tick and reassigns. That removes four hooks. |
| A person dies | `succession._die` | They keep their last position (shown in the record). Their workplace is empty until someone else takes the job. A dead **player character** also gets a grave record (6.9). |
| A dungeon is made or ends | `gods.god_acts`, `dungeon_ops.create_lair`, `dungeon_ops.collapse` (it clears `zone.dungeon`) | Open or close the dungeon site. On close, anyone inside is moved to the zone. |
| A settlement is destroyed | `succession._settlement_governors` (deletes it and clears the zone mark) | Close its site and all its places. Everyone there is re-homed by the pass. |
| A temple is built or destroyed | `rules.apply_effects` `build_temple`, `temple_damage` | Add or close a temple place. |
| A governor changes | `succession._settlement_governors` | The new governor's workplace becomes the town hall. The pass does it. |

Three hooks are real (dungeon, settlement, temple). Everything else is handled by the pass.

### 6.5 Cost at about 700 people

I wrote a throwaway version of the pass (schedule, workplace, home and square, index built) and ran it over the real 652 people, 20
times: **0.83 ms per pass**. Two passes per action tick is under 2 ms against about 570 ms for the tick, so about 0.3%. The real pass
adds the re-home check, the workplace comparison and the home-kind lookup, so allow 3 times that. It uses no random draws. Memory is
a few short strings per person. The place index is a dict of lists built once per pass. Home places add no objects: a person at home
is one more string key in the index (about 650 keys at night).

Not measured: the pass inside a real run, and the first placement of everyone at build (a one-off). Feature building was not timed
(it is a one-off at build, over 280 zones).

### 6.6 Sleep, wait, and the inn

Two player controls, with different jobs.

| | **Wait** | **Sleep** |
|---|---|---|
| What it is | A pacing control in the session: run beats until a time, or until something needs the player. | An intent. It changes the person. |
| In the input log | No. Beats with no intents are already a valid log. | Yes: `Intent(kind="sleep", payload={"at": "inn"})` or `{"at": "home"}`. |
| Engine state | None. | `person.asleep_until` is set to the first beat of the next `wake_hour` (6). |
| Effect | Time passes. | At wake: full hit points and mana, as `rest_at_guild` gives (`combat.full_rest`, `mana.rest`). While asleep the person takes no intents except `wake`, and the session skips beats until the wake beat or until something wakes them. |
| Where | Anywhere that is safe to stand. | Only at a place of a kind with `lodging: true` (an inn), or at the person's **own** home place. |

**At an inn.** The fee is `location.inn.fee`. It is paid to the inn's **keeper**: the lowest-id living person whose `workplace` is that
inn. The payment is `money.transfer(("person", sleeper), ("person", keeper), fee, "a room at the inn")`, so it is on the coin
ledger and conserves coin. If the inn has no keeper, there is no lodging ("no one keeps this inn"). If the sleeper cannot pay, they
cannot sleep there. A keeper need not be on shift: the inn is open all night (6.1, the inn's `shift`).

**At home.** Free. Only a controlled person who has a `home` (a person taken up with `claim`, who has one from build) and who is
standing at their own home place. A newly created character has no `home` and so sleeps at inns. Buying a home is later work.

**Not the guild.** `adventuring.rest_at_guild` still pays the guild for the CPU adventurers until G10. It is not touched before
then. Moving it changes coin flows, the guild's purse (which is already short: `PROJECT_REFERENCE` open problem 0d) and the digest.
At G10 it moves to the inns with a balance run (task T15).

**Safety.** A sleeper cannot be affected by other people's actions while asleep at an inn or home in the slice (as `held` people
cannot, `playerchar.untouchable`). Waking early for an event is the session's fast-forward rule (W8), not the engine's.

### 6.7 Homes and visits

A home is where a person is "at home". It is not a `Place`.

- **Status.** A person at home has `site = home` and `place = "<site>/home:<person id>"`. The pass sets it in sleep hours (6.1, step 5).
- **Kind.** Its `home_kind` (hovel, cottage, townhouse, manor) comes from social class (4.8). The kind gives the label and description a
  visit shows.
- **Drawing it.** `locations.home_view(world, person_id)` makes a place-shaped view on demand: kind, label, description, the owner's name,
  and who is there (everyone whose `place` equals the id). It is built per request and never stored, so 650 homes cost nothing.
- **Who can visit.** A controlled person may `move` to the home of a **known** person: one in their `met` list, who has a `home` in the
  site they are standing in (a home in another site is reached by travelling to that site first). The page lists these in
  `exits.homes`. The list shows the person and their home kind, not whether they are in.
- **The walk.** A `walk` leg to `"<site>/home:<id>"` costs the site's `walk_beats` plus `location.visit.extra_walk_beats`.
- **On arrival.** If the owner is at home, the visitor takes the same place string and they can talk (every same-place check works).
  If not, the leg ends where the visitor started and the event says "no one answers at X's door" (kind `failed`, for the player only).
- **Privacy.** Only the owner and visitors share the place. A visitor is "at the door": the rule for later is that the owner may refuse.
  Not in the slice.
- **Where the person is otherwise.** In the day a person with no workplace is at the square, so a player who wants to speak to a
  villager can find them there, and at night at home.

### 6.8 The calendar

A first-class calendar, in `schedule.py`, read by everything that needs a day or an hour. It stores nothing: it is a pure function of
the beat and config, so it needs no save change.

```yaml
calendar:
  start_day: 1               # the day number at beat 0
  start_hour: 0              # the hour at beat 0 (low priority: players join a world already running)
  year_days: 360             # days in a year; room for seasons
  phases: {night: [22, 5], dawn: [5, 8], morning: [8, 12], afternoon: [12, 18], evening: [18, 22]}   # hours, from to; night wraps
  seasons: []                # empty for now. Later: [{id: spring, from_day: 1, to_day: 90}, ...] tiling year_days
```

```python
@dataclass(frozen=True)
class Calendar:
    beat: int            # world.cycle
    day: int             # the day number, counting from start_day: "Day 3"
    days_passed: int     # whole days since beat 0: the number the balance bar and the reports use
    hour: int            # 0..23
    minute: int          # 0..59, six minutes a beat
    phase: str           # "night" | "dawn" | "morning" | "afternoon" | "evening"
    day_of_year: int
    year: int
    season: str          # "" until seasons are configured
```

- `schedule.day_beats(content)` is `round(time.day_hours * 3600 / time.clocks.beat_seconds)`, which is 240. `session.time_units` and
  `tests/balance/harness.py` (`BEATS_PER_DAY = 240`) call it. There are then two fewer copies of the number.
- `schedule.calendar(world, content)` and `schedule.calendar_at(beat, content)` return a `Calendar`.
- `schedule.hours_until(world, content, hour)` and `schedule.beat_of_next(world, content, hour)` give Sleep its wake beat and the
  page its "opens at" and "wait until" times.
- The page shows `Day 3, 14:20` from the API block `time` (8.4). It does not recompute it, so `player_page.html` `clockOf` goes.
- The balance bar reports in days: `days_passed`, as the harness already does (`--days`). Daryl's answer: "track days past".
- Seasons are only reserved. A season will be read as `calendar.season`, and a rule that wants one reads it from there. Nothing in
  this design uses it. The phase names are for display and for the hour of a Sleep.
- The slow clock fires at beat multiples of 240, which is `start_hour` o'clock, not midnight, if `start_hour` is not 0. That is one
  more reason to leave it at 0.

### 6.9 Player death, and keeping the dead

`location.encounter.road_death` stays `false` through G3 (Daryl). Player death comes later, with a resurrection, and a player makes a
new character after a death. What the location model must do now is **keep the data**.

What happens today (`succession._die`): the dead person moves from `world.npcs` to `world.dead`, keeping every field, including
`controlled_by`, `zone`, `site` and `place`. `playerchar.released_on_death` adds the player to `world.released_players` and the
session offers character creation. Their gear is dropped on the ground (`gear.drop_all`: owner `None`, in the region). Nothing prunes
`world.dead` (`retention.trim` leaves it alone), and `money.total_coin` counts the dead's purses.

What the design adds:

| Item | Design |
|---|---|
| A grave record | `world.graves[person_id] = {"player": id, "cycle": n, "zone": ..., "site": ..., "place": ..., "cause": ..., "gear": [gear ids dropped], "inventory": {...}}`, written by `playerchar.released_on_death` for controlled characters only. `graves` is saved. |
| Never pruned | An entry of `world.dead` that has a grave is kept for ever: no retention, no trimming, no reuse of its id. A test pins it. |
| A new character | `session.create_character` already allows one when the old character is not in `world.npcs`. The id scheme has a hole (14.13), fixed by a per-world counter so a new id never meets a dead one. |
| Restoring (later) | Move the person from `world.dead` back to `world.npcs`, set `power` above `succession.death_power` (or `resolve_deaths` kills them again at once), full hit points, place them at an inn or the grave's site, and re-own what gear can be found from `graves[id]["gear"]`. The model keeps the data for this. The rules for it (cost, who may, what is lost) are a separate design. |
| Stand-in and held people | Cannot die today (`playerchar.untouchable`). Unchanged. |

## 7. Travel

### 7.1 The graph

The zone grid is the graph. A zone joins its four neighbours (`z{x±1}-{y}`, `z{x}-{y±1}`), the same Manhattan distance
`gods._zone_distance` and `wild.steps_from_settlement` already use. No edge list is needed. A zone can be marked blocked later.

A step from A to B costs `(cost[terrain A] + cost[terrain B] + 1) // 2` beats. It is symmetric, so a route and its return cost the same.

Measured with the first-guess costs, shortest paths among the 9 settlements, in beats (10 beats is one in-game hour):

| From, to | Beats | In game |
|---|---|---|
| Capital to Millbrook | 30 | 3 h |
| Lowmere to Fenwick | 23 | 2.3 h |
| Capital to Lowmere | 48 | 4.8 h |
| Capital to Ashford | 66 | 6.6 h |
| Capital to the brood lair (`z10-0`) | 151 | 15 h |
| The farthest zone from the capital | 393 | 39 h |
| Capital to Briar Ford | 127 | 12.7 h |

At the time-skip pace the cost is the simulation, not the clock: 151 beats is 12 action ticks, about 7 s on this machine.

**Ties.** Dijkstra with neighbours taken in zone-id order and the heap key `(beats, zone id)`. The same inputs always give the same route.

### 7.2 A trip is state on the person

`person.trip` holds the remaining legs. A leg is one of:

| Leg | Meaning | Beats |
|---|---|---|
| `walk` | Place to place inside the current site. The target may be a virtual home id (6.7): then the cost is `walk_beats[site size]` plus `visit.extra_walk_beats`, and the leg fails at its end if the owner is not at home. | `walk_beats[site size]` |
| `exit` | Leave the site into the open country of its zone. Sets `site` and `place` to `""`. | 0 |
| `road` | One step to the next zone. Calls `set_zone`. | the step cost |
| `enter` | Arrive at a site's gate. | 0 |

Moving inside a settlement is quick: 1, 2 or 3 beats a hop (a village, a town, a city), as the plan says.

Each beat, `travel.advance_trips` runs for the people who have a trip (sorted by id). While the beat is at or past `trip.ready`, it
completes the next leg and sets `ready` to the beat plus the following leg's cost. One leg a beat at most. Because it runs every beat,
a trip does not wait for the action clock.

Stage order in `run_cycle`: player intents apply (a `move` starts or replaces a trip), then trips advance, then the existing
stages. A choice therefore starts on the beat it is made, as TIMESCALE decision 3 asks.

Arriving needs the place to be open to be of use, but not to enter. A player may walk to a closed smithy and find it shut.

### 7.3 A player's trip is an intent in the input log

`Intent(kind="move", payload={"to": {"type": "place" | "home" | "site" | "zone" | "stop", "id": "..."}})`. For `home` the id is the
person whose door it is. A second new kind, `Intent(kind="sleep", payload={"at": "inn" | "home"})` (6.6), is logged the same way.

- `inputlog.record` already stores every intent from a player, keyed by beat and player id, and `intents_for` rebuilds them for a
  replay. The only change is that `run_cycle` must accept the new kinds: it raises `ValueError` on an unknown one today.
- The log holds the destination, not the route. The route is a pure function of the world, so a replay gets the same one.
- `session.queue_move(player_id, to)` checks the destination against `locations.exits(...)` and stores the intent as `queue_enter` does.
  The engine checks it again when it applies it, and a failure is an event of kind `failed`.
- `stop` ends a trip where the person is: on the road, in open country.
- One trip a person. A new `move` replaces the old one.

### 7.4 Encounters

On completing a `road` leg into a zone that has no settlement, at beat `b`:

```
rng = random.Random(f"{seed}:road:{person.id}:{b}")        # keyed by purpose, person and beat
here = sorted wild creatures whose zone is this zone        # wild.wild_in_zone
if here:      foes = the first 3 by id                       # they are there: it is certain
elif rng.random() < encounter.chance[band]:                 # band from wild.band_for_steps
              foes = one ephemeral creature from content.wild of that band, chosen by rng
else: no encounter
```

On an encounter the beat's thread runs `combat.fight` with the player's seat as a controller, exactly as `expedition.run` does for a
dungeon room (`combat.seated_controllers`, `can_flee=True`). The cycle waits on the seat, as it does today.

| Outcome | Effect |
|---|---|
| Win | `wild.xp` experience through `pending_xp`. A persistent creature is removed from `world.npcs`, as `wild.resolve_wild` does. The trip goes on. |
| Flee | The person goes back one zone. The trip is cancelled. |
| Downed | The player's character falls: the world waits for their choice (`fall.py`). If they live (the wheel, or luck) they wake at the gate of the nearest settlement at 1 hit point, trip cancelled; if they die the grave says where they fell. (This was `road_death: false`, "nobody dies on the road", until the permadeath screen.) |

Three things the code does not do today and the build must add:

1. **A wild creature has no fighter.** `wild.spawn_wild` makes an `NPC` with only a power from its rating and `cls="brood_spawn"`. It
   has no stats, no abilities, and does not store which `wild.yaml` entry it came from (the name is the label, and the tags hold the rating).
   `combat.combatant_of_person` would give it nothing. So the build adds `NPC.wild_kind` and a `combatant_of_wild(content, kind)` that
   reads `stats` and `abilities` from `wild.yaml`.
2. **Calibration.** A rank F character should beat a near-band creature most of the time. Check it against the rank F dungeon rooms
   (`dungeons.yaml`) the same way the dungeon ladder was set.
3. **Density is low** (`wild.cap_per_region: 4`, `spawn_chance: 0.25` once a day), so a trip with persistent creatures only would
   almost never be interrupted. That is why there is a per-step chance too.

Raiders are off (`raids.chance: 0.0`). When on, they stand at the gate of the settlement they strike, and are met by being at that
gate (scope `place`, section 8). No travel code is needed.

## 8. The "same place" rule and its switch

### 8.1 The switch

```yaml
location:
  rules:
    player:                       # filled at G3
      smith_in_region: place
      enchanter_in_region: place
      trainer_in_region: place
      commoner_in_region: place
      noble_in_region: place
      npc_in_region: place
      human_in_region: place
      hostile_in_region: place
      rival_temple: place
      venue: place                # the actor must stand at a place of the action's venue kind
    cpu: {}                       # G10: add one kind at a time
```

A scope is `region` (today's rule), `zone`, `site` or `place`. A kind not listed is `region`. `venue` is not a target kind: it
switches on the check that the actor stands at the right kind of place for the action's `venue`.

Why per kind and per audience, not one flag:

- A single flag moves every CPU at once. G10 must go one kind at a time, with a balance run between, so the risk of each is seen.
- The kinds differ in risk. `hostile_in_region` covers 152 of the 242 actions and decides battles of the small kind. `commoner_in_region`
  feeds recruiting and so the realm's power. `smith_in_region` is two actions.
- The names of the kinds do not change. `smith_in_region` keeps its id; its meaning follows the config. Renaming would touch the content,
  the validator and the docs for no gain.

Order for G10, safest first: `smith_in_region`, `enchanter_in_region`, `trainer_in_region`, `noble_in_region`, `commoner_in_region`,
`npc_in_region`, `human_in_region`, `hostile_in_region`, then `venue`.

### 8.2 One function

```python
locations.in_scope(world, actor, other, scope) -> bool     # region, zone, site or place
locations.scope_for(world, actor, kind) -> str             # reads location.rules.player or .cpu by whether actor.controlled_by
```

It replaces the comparisons `target.region != actor.region` in six branches of `rules.requirements_met` (`npc_in_region`,
`noble_in_region`, `commoner_in_region`, `human_in_region` / `hostile_in_region`, `trainer_in_region`) and the filters in
`agents._candidate_targets`. When the scope is `region` it must call the code that is there now, unchanged, including the
`region_npcs` index in the decision phase. That is what keeps the CPU path and the digest as they are.

### 8.3 What stays regional

The rule decides **who can act with whom**. It does not decide who pays or what is in stock. These stay region level and are not part of
the switch: `price`, `region.stock`, `customers_coin`, `pay_from_locals`, `levy` and `loot`, famine, `produce_and_eat`, and the
terrain requirement. A market place is where the actor must stand; the goods and the customers are still the region's.

### 8.4 Other player-facing changes at G3

| Where | Today | At G3 |
|---|---|---|
| `playerchar.log_off` | "Only in a town": true if any settlement is in the person's **region**. A person on the open road can log off. | At a place whose kind offers `log_off` (the inn). Held people stay at their place. |
| `dungeon_choices.enter_dungeon`, `session.dungeon_options` | `person.region in dungeon.known`; companions must share the region. | The person must be at the dungeon's `mouth`. Companions must be at the same place. The rumour check stays. |
| `agents.player_menu` | Lists every target in the region. | Lists targets in scope, plus a reason for the ones not here ("the smith is at the smithy"). |
| `session.player_view` | Shows `region`. | Adds `location` (shape below). |

```json
"location": {
  "time": {"beat": 722, "day": 4, "days_passed": 3, "hour": 14, "minute": 20, "phase": "afternoon", "season": ""},
  "region": {"id": "capital", "name": "Capital"},
  "zone": {"id": "z2-3", "x": 2, "y": 3, "terrain": "plains", "features": [{"id": "river:2", "title": "Axis River"}]},
  "site": {"id": "settlement:capital-capital", "kind": "settlement", "size": "city", "name": "Capital"},
  "place": {"id": "...", "kind": "smithy", "name": "The Axis Anvil", "open": true, "closes_at": 18},
  "here": [{"id": "brannoc", "name": "Smith Brannoc", "role": "blacksmith", "services": ["enhance_gear"]}],
  "exits": {"places": [{"id": "...", "kind": "inn", "name": "...", "beats": 3, "open": true}],
            "homes": [{"person": "mira", "name": "Mira the Needle", "home_kind": "cottage", "beats": 4}],
            "zones": [{"id": "z3-3", "terrain": "plains", "beats": 10, "site": null}],
            "sites": [{"id": "...", "name": "Lowmere", "beats": 48}]},
  "actions": {"sleep": {"available": true, "at": ["inn"], "fee": 1.0, "wakes": "06:00", "why_not": ""},
              "wait": {"until": [{"hour": 8, "label": "until the smithy opens"}]}},
  "trip": {"dest": {"type": "site", "id": "..."}, "beats_left": 31, "legs_left": 3},
  "asleep": null
}
```

A home place, when a player stands in one, is the same block with `"place": {"id": "<site>/home:mira", "kind": "home", "home_kind":
"cottage", "label": "Cottage", "description": "...", "owner": {"id": "mira", "name": "Mira the Needle"}, "open": true}`. It is made on
the request and not stored. `here` lists the people at the same place id, as for any place.

Hidden people (`hidden`) are left out of `here`. Held and stand-in characters appear as "resting" and cannot be targeted
(`playerchar.untouchable`). The page shows arrivals and departures by comparing two views, not by engine events, so G2 adds no
events. `time` is the calendar (6.8). `zone.features` lets the page say "by the Axis River".

## 9. Determinism and saves

### 9.1 Randomness

Rules: no draw from the beat's shared stream (`random.Random(f"{seed}:{n}")` in `run_cycle`), because one extra draw would shift every
later one and move every digest. Each purpose has its own stream, keyed by what it is for. Sorted iteration everywhere. No `hash()`
(string hashing is randomised) and no set order.

| Purpose | Key |
|---|---|
| A feature's name and title | `f"{seed}:feature:{feature.id}"`, with a salt on a clash |
| A settlement's auto name | `f"{seed}:settlement:{region id}:{n}"` |
| Place names | `f"{seed}:places:{site.id}"` |
| A person's home site | `f"{seed}:home:{person.id}"` |
| Road encounters | `f"{seed}:road:{person.id}:{beat}"` |
| The positions pass, the calendar, Sleep | none. Pure functions of the world and the beat. |

Integer beats are used for all costs. The only floats are encounter chances compared with `rng.random()`, as elsewhere.

### 9.2 Save format 2

`saves.FORMAT_VERSION` goes from 1 to 2. `saves.load` gets a chain of migrations (`1 -> 2`) instead of refusing.

A version 1 world has no `sites`, `places`, `features` or `graves`, and no `Trip`. The migration:

1. **Adds the new content to the carried content.** The pickled `World` holds its own `Content` and `settings`. Both lack
   `places`, `location` and `calendar`. Rebinding to the current content would change the rules of an old save; instead the migration
   adds only the new sections (`content.places`, and `location:` and `calendar:` into `settings`, which is the same dict as
   `content.config`). The saved rules keep working.
2. Sets the new `World` fields (`sites = {}`, `places = {}`, `features = {}`, `graves = {}`, `place_index = None`).
3. Runs `features.build_features(world, content)` and then `places.build_places(world, content)`. Names come from the seed and sites
   from the settlements and zones, so **a migrated world has the same features and the same places as a fresh build of the same seed**.
   The test pins this. Settlement names in the save are not touched.
4. Places every person, controlled people included, at the arrival rule. A held character is put at the first inn. `home` and
   `home_kind` come from the same rule as at build. The pass then keeps CPUs consistent from the next action tick.
5. Rebuilds dungeon sites from `world.dungeons` with status open.
6. Fills `world.graves` for each dead person with `controlled_by` set, from what `world.dead` holds (position, cause, no gear ids: they
   are not recorded in a v1 save).
7. Keeps `world.settings["seats"]` as `saves.save` does (they are removed for the pickle).

`same_build` is false for any older save already, so the page already tells the player a save is from another build.

New fields with plain defaults (3.3) load on their own; steps 2 and 3 cover the rest. The input log is unchanged and old entries stay valid.

### 9.3 Which digests move

| Digest | At G2 to G9 | At G3 | At G10 |
|---|---|---|---|
| `tests/test_determinism_pypy.py` `EXPECTED_PYPY_312` (30 beats, `demo`, `blacksmith`) | **Must not move.** It hashes event texts and `(id, power, faction, region, xp)`. G2 adds state, no events, no draws on the shared stream, no change to `region`. | Must not move (the scripted `blacksmith` scenario has only legacy `Player` intents). | Moves. Re-record on purpose. |
| Scripted playtest 30 cycles, `3ab1fc588e53b7aa` | Must not move. The player stands somewhere and does nothing about it. | **Moves.** The script must `move` to the smithy and so on. Re-record. | May move. |
| Dungeon run, `441fc203bbd732cd` | Must not move. | **Moves.** The character must travel to the dungeon mouth first. | |
| Balance harness, `tests/balance/harness.py` | Bit for bit the same. | Same. | Compared, not equal (section 10). |
| Test cache `tests/snapshots.py` | New fingerprint on any source change. Expected. | | |
| New digest of positions | Recorded at G2: a hash of `(id, zone, site, place)` over the first day. | | |
| New digest of features and names | Recorded at T4: a hash of every feature `(id, kind, name, title, zones, course, anchor)` and every site and place name, on four seeds. A change in a syllable list changes it, on purpose. | | |

A move in the first row before G10 means the model reached the CPUs. That is the signal.

## 10. Invariants

Added to `invariants.check_invariants`, gated on `location.enabled and location.strict`.

| # | Invariant |
|---|---|
| I1 | Every living person has a `zone` that exists. |
| I2 | `person.region == zones[person.zone].region`. This is the one that catches a forgotten writer. |
| I3 | If `site != ""`, the site exists, `sites[site].zone == person.zone`, and `place` is **either** a place of that site, **or** a home id `"<site>/home:<owner>"` whose owner is a living person with `home == site` and a `home_kind`. If `site == ""`, `place == ""`. |
| I4 | A person with a `trip` is at `site == ""` or inside the first leg's site. Legs are in a legal order. |
| I5 | `home` is `""` or a settlement site of the person's region, and then `home_kind` is a key of `homes.kinds`. `workplace` is a place whose kind matches their class (or empty), in a site of the person's region. |
| I6 | Every settlement has a site with at least one `gate` and `square`. Every open dungeon has a site with one `mouth`. No site points at a zone that lacks its mark. No place has kind `home`. |
| I7 | Every `Site.places` entry exists and points back at the site. Place ids are unique. |
| I8 | Every controlled person has a zone, a site or open country, and a place. They are never unplaced. |
| I9 | `Guild.place` and `Temple.place` exist and are of the right kind. |
| I10 | Moving touches no ledger: coin, power and gear counts are equal before and after any `move`, in a test. Sleep moves exactly the fee, from the sleeper to the keeper. |
| I11 | **Sleep.** `asleep_until >= beat` implies the person is at a `lodging` place, or at their own home place, and holds no trip. |
| I12 | **Graves.** Every person in `world.dead` with `controlled_by` set has a record in `world.graves`. No id is in both `world.npcs` and `world.dead`. A grave's person is never removed from `world.dead`. |
| I13 | **Features.** Every feature's zones exist and have the terrain it was made from. A river's course is a chain of zones, each one four-neighbour from the next. Feature names are unique, and none equals the name of a region, a faction or an authored settlement. Every `Site.feature` is a feature or `""`, and is within `reach` of the site's zone. |
| I14 | **Calendar.** `calendar(world).hour` is in 0 to 23, `days_passed == beat // day_beats`, and `phase` is one of the configured phases. |

The check "everyone is placed" runs only on a beat when the action clock was due, because that is when the pass has run. That is why
validation rule 15 matters.

## 11. Test plan

New files under `tests/`. Each test runs on PyPy 3.12.

| File | What it proves |
|---|---|
| `test_places_content.py` | `places.yaml` loads. Each validation rule (4.6) fails on a broken copy, with the message. A content folder with no `places.yaml` builds a world with no sites. |
| `test_places_build.py` | Every settlement has a site and its plan, plus places for its staff. Names are unique in a site, identical on a rebuild of the same seed, different for another seed. Every smith has a smithy. `site:` in `world.yaml` is honoured. A region with no settlement places people in open country. **No place has kind `home`.** Every person in a settled region has a `home` site and a `home_kind` from the rules (a villager has a hovel, a king a manor). |
| `test_features.py` | Features are the same on two builds of a seed, and on a migrated v1 save. Counts and sizes match the table in 4.7 on four seeds. Every settlement has a feature within `reach`. A river course is a chain of neighbouring zones. Names: 2 or 3 syllables, 4 to 9 letters, unique, none in `avoid`, no letter three times running. `names.join` drops a doubled letter. A world with no feature near a settlement falls back to a plain name. A `name: auto` settlement is named from its feature ("Axisford" shape) and a taken name is redrawn. Authored settlement names do not change. Terrain is untouched (zone terrains equal a build without features). |
| `test_features_map.py` | The data contract for the map: `topo_svg` on a world with features draws the labels and river lines, with fog hiding a label whose anchor is unknown, and draws exactly as before on a world with `features == {}`. (Owned with the map engineer's `tests/test_topomap.py`.) |
| `test_positions.py` | Fixed beats give fixed places for a smith, an innkeeper, a farmer, a guard and an adventurer (work, night, evening). At night a person is at their home place id, and two people with the same home id share a place. The pass is idempotent. Controlled and wild people are skipped. Reclass changes the workplace and can change the home kind. A person moved by `brood.expand` or `travel_trade` is re-homed. It runs under a time budget at 700 people. |
| `test_homes.py` | `home_view` builds a place-shaped view from the kind and owner, and nothing is added to `world.places` or saved. A visit to a known person's home succeeds when they are at home and fails with "no one answers" when not. A person not in `met` is not offered. A visit costs the walk plus `extra_walk_beats`. The visitor and owner share a place, so same-place talk works. |
| `test_sleep.py` | Sleep needs a lodging place or the person's own home. The fee goes from the sleeper to the keeper through `money.transfer` and the coin ledger balances. No keeper means no sleep. A sleeper who cannot pay cannot sleep. At the wake beat, hit points and mana are full. A sleeper takes no other intent. The intent replays from the input log. `rest_at_guild` still pays the guild for CPUs. |
| `test_calendar.py` | `calendar_at` gives day, hour, minute and phase at set beats, with and without `start_hour`. `days_passed == beat // 240`. `beat_of_next(hour)` is right across midnight. Seasons off gives `season == ""`. A configured `seasons` list that does not tile `year_days` is a validation error. `session.time_units` and the harness read `schedule.day_beats`. |
| `test_graves.py` | A controlled person who dies is in `world.dead` and has a grave with their place, cause and dropped gear ids. `retention.trim` and a fast-forward keep it. Their id is never reused by a new character, including after raiders scatter (14.13). The player can create a new character at once. Saved and loaded, the grave is still there. |
| `test_location_region.py` | Over 100 beats on three seeds, I2 holds for everyone after every action tick. |
| `test_travel.py` | Step cost is symmetric. Routes are the same on two runs and tie-break by zone id. A trip advances one leg a beat. A `move` replaces a trip and `stop` ends one. A trip saved and loaded half way finishes the same. A replay from the input log gives the same final state. |
| `test_encounters.py` | Same seed and beat give the same encounter. A creature in the zone is always met. A seated fight waits for the player's turn. Flee and win leave a valid position; a beaten player waits on the wheel where they stood, then wakes at the gate or is buried where they fell. (`test_fall.py` has the rest.) `combatant_of_wild` reads `wild.yaml`. |
| `test_same_place.py` | With empty rules, `_candidate_targets` and `requirements_met` return exactly what they did (compared against the old functions over a built world). With `smith_in_region: place`, a player at the inn cannot commission, at the smithy at 09:00 can, at 20:00 cannot (closed, "the smith has gone home"). A CPU is unaffected. |
| `test_location_saves.py` | A version 1 pickle loads. After the migration its places equal a fresh build's. It runs on and passes the invariants. A fixture is written once by the code before this change and checked in. |
| `test_location_invariants.py` | Each invariant fires on a broken world and is silent on a good one. Moves leave the ledgers unchanged (I10). |

Existing tests that change: `tests/test_tooling.py` (the `FILES` set), `tests/test_saves.py` (format number). The others should pass
untouched, and that is checked, not assumed.

Also, by milestone:

| Milestone | Check |
|---|---|
| G2 | Full PyPy suite. `EXPECTED_PYPY_312` unchanged. Balance harness identical to before, on seeds `alpha`, `beta`, `gamma`. Positions digest recorded. Pass cost measured in a real run. |
| G3 | Scripted playtest extended with the walk and the trip. Both playtest digests re-recorded and noted in `PLAYABLE_PLAN.md`. A browser check of the location header, the place list and a trip (desktop and 375 px, keyboard). |
| G10 | One kind at a time: harness on the three seeds before and after; population, famine, treasuries, deaths and realm score compared. A kind that moves a metric more than the noise between two seeds' runs is held back. |

On "100 cycles": a cycle is now a beat, and the slow clock is every 240. A 100-beat run never reaches a slow tick, and never runs
food, famine, levies or population. Daryl's answer (13.1, decision 10) is to run the balance bar **in days** and to track days past.
So the harness reports and is told its length in days (`--days`), using `schedule.calendar_at(...).days_passed`, and the G10 bar is
`--days 3` on `alpha`, `beta` and `gamma` at the least. How many days the bar should run is question 13.2.4.

## 12. Implementation tasks

Ordered. Each names its owner, the files it touches and its done criteria. Owners are suggestions: **Engine** is the game systems
engineer, **Front end** the front-end engineer, **Maps** is Atlas (`topomap.py`), **Design** the RPG and narrative designer. The
engine tasks are `T1` to `T15`; front-end tasks are `F1` to `F4`; map tasks are `M1` to `M3`.

Every engine task up to T12 ends with the same three checks: the full PyPy suite passes, `EXPECTED_PYPY_312` (the 30-beat digest) has
not moved, and the balance harness is unchanged. Say so in the task's status line when it lands.

### 12.1 Engine tasks

| # | Task | Owner | Files | Done when | Depends on / parallel |
|---|---|---|---|---|---|
| T1 | **Model and save format.** `Site`, `Place`, `Feature`, `Trip`. The new fields on `NPC`, `World`, `Guild` and `Temple` (3.3). `FORMAT_VERSION = 2` and a migration chain that adds the new content sections, sets the new `World` dicts empty and does nothing else yet. `places.yaml` optional on load. No behaviour. | Engine | `model.py`, `saves.py`, `content.py` (optional file), `studio.py` (two loops over `FILES`), `tests/test_tooling.py`, `tests/test_saves.py`, a v1 save fixture | A v1 save made by the **current** code, checked in, loads, migrates and runs on. Suite passes. Digest unchanged. | First. Then T2, T3, T8 run beside it. F1, F2 and M1 start from its field names. |
| T2 | **Calendar.** `schedule.Calendar`, `day_beats`, `calendar`, `calendar_at`, `hours_until`, `beat_of_next`. `calendar:` in `config.yaml` (6.8). The `time` block in `session.state()` and `session.player_view()`. `session.time_units` and `tests/balance/harness.py` read `day_beats` and report `days_passed`. | Engine | `schedule.py`, `config.yaml` (both folders), `session.py`, `tests/balance/harness.py`, `content.py` (validation rule 20), `tests/test_calendar.py` | `test_calendar.py` passes. The harness prints the same numbers as before, by day. The page can read the `time` block. | With T1, T3. F1 needs it. T6 and T10 need it. |
| T3 | **Content and validator.** `places.yaml` in both folders: kinds, services, plans, weights, home kinds, feature rules, syllables, name patterns. The `location:` section. `venue:` on the tagged actions. `site:` on the eight service people and the governors. `places_problems` for rules 1 to 19 of 4.6. | Engine, with Design writing the words (home descriptions, syllables, patterns, `avoid`, place hours) | `content/places.yaml`, `content_staging/places.yaml`, `config.yaml` (both), `actions.yaml`, `world.yaml`, new `places.py` (validator part), `content.py`, `tests/test_places_content.py` | Each rule has a failing test with its message. The real content validates. A folder without `places.yaml` still loads. | With T1, T2. T4 and T5 need it. |
| T4 | **Features and names.** `names.make_name`, `names.join`; `features.build_features` (zones to rivers, lakes, hills, mountains, woods, marshes, with courses, anchors and names); the call in `build_world` right after `generate_map`; `name: auto` settlements; the migration step; invariant I13; the features digest. Terrain is not touched. | Engine | new `features.py` and `names.py`, `content.py`, `saves.py`, `invariants.py`, `tests/test_features.py` | 4.7's counts hold on four seeds. Same features on a migrated v1 save. Every demo settlement has a feature within reach. Zone terrain is identical to a build without features. | T1, T3. **M1 switches from fixtures to real data when this lands.** |
| T5 | **Build places and homes.** `places.build_places`: sites, `Site.feature`, plan, staff places, names with `{feature}`, `workplace`, `home` and `home_kind` (4.8), `Guild.place`, `Temple.place`; the migration step; invariants I1 to I3, I5 to I7, I9. No home place is made. | Engine | `places.py`, `content.py`, `saves.py`, `invariants.py`, `tests/test_places_build.py`, `tests/test_location_saves.py`, `tests/test_location_invariants.py` | A fresh world and a migrated v1 world have equal places and homes. No place has kind `home`. Invariants hold over 100 beats on three seeds. | T3, T4. **The narrow point.** M2 starts when it lands. |
| T6 | **Positions pass and home status.** `locations.settle` (before decisions and after actions), `set_zone`, `home_place_id`, `home_kind_of`, `home_view`, the place index, `met`, the re-home check, venue overrides. Hooks in `cycle.run_cycle`. No events. | Engine | new `locations.py`, `cycle.py`, `tests/test_positions.py`, `tests/test_homes.py` (the view part), `tests/test_location_region.py` | The tests pass. I2, I3 and I8 hold. Pass cost is measured in a real run and written in section 6.5. A person at night is at their home id. Digests unchanged. | T5, T2. T7, T8 beside it. |
| T7 | **Run-time sites.** Dungeon made and ended, settlement destroyed, temple built and destroyed. | Engine | `gods.py`, `dungeon_ops.py`, `succession.py`, `rules.py` (`build_temple`, `temple_damage`), tests | A dungeon made at run time has a site, and people inside are put in the open country when it ends. A destroyed settlement leaves no dangling place or home. | T5. Beside T6, T8. |
| T8 | **Graves and character ids.** `world.graves` written for a dead controlled character; `world.dead` entries with a grave are never pruned (a retention test); a per-world counter for new character ids; the migration step; invariant I12. | Engine | `playerchar.py`, `session.py` (`create_character`), `model.py` (a `next_character` int), `retention.py` (a guard and a test), `saves.py`, `tests/test_graves.py` | A dead player character is kept whole and listed. A new character gets an id no other person ever had. | T1 only. Beside T2 to T7. |
| T9 | **Trips and visits.** `travel.py`: costs, `route`, legs, `Trip`, `advance_trips`. `Intent(kind="move")` (place, home, site, zone, stop) in `run_cycle` and the input log. `session.queue_move`. `locations.exits`, with `exits.homes` from `met`. | Engine | new `travel.py`, `cycle.py`, `inputlog.py`, `session.py`, `locations.py`, `tests/test_travel.py`, `tests/test_homes.py` | Trips replay from the log. Save and load mid-trip. Costs match 7.1. A visit to a home succeeds or fails as 6.7 says. | T6. Beside T10, T11. |
| T10 | **Sleep and the inn.** `Intent(kind="sleep")`, `asleep_until`, wake and restore, the fee from sleeper to keeper through `money.transfer`, `lodging` places, the `actions` block of the view, invariant I11. `rest_at_guild` untouched. | Engine | `cycle.py`, `locations.py`, `playerchar.py`, `session.py`, `tests/test_sleep.py` | 6.6's tests pass. The coin ledger balances. The intent replays from the log. | T6 and T2. Beside T9, T11. F4 needs it. |
| T11 | **Encounters.** `NPC.wild_kind`, `combatant_of_wild`, the road roll, the seated fight, the outcomes. A calibration note: an F-rank character's win rate against near-band creatures. | Engine | `wild.py`, `combat.py`, `travel.py`, `tests/test_encounters.py` | 7.4's tests pass. The note is in this document. | T9. Beside T10. |
| T12 | **The rule and the player view.** `locations.in_scope`, `scope_for`, the six branches in `rules.py` and `agents._candidate_targets`, `player_menu` reasons, `log_off` at a lodging place, the dungeon mouth in `dungeon_choices`, the `location` block of `session.player_view` (8.4). `location.rules.player` filled. | Engine | `locations.py`, `rules.py`, `agents.py`, `playerchar.py`, `dungeon_choices.py`, `session.py`, `config.yaml`, `tests/test_same_place.py` | With empty rules, behaviour is identical to before (old against new). With the player rules, a player can reach the smith. The two playtest digests are re-recorded on purpose and noted in `PLAYABLE_PLAN.md`. | T6, T9, T10. F2, F3 and M3 go live on it. |
| T13 | **First service: enhance at the smithy, with pickup.** After the smith finishes, gear whose owner is a controlled person is held at the smithy, ready, and the owner collects it with a new `collect_gear` action at the smithy. (CPU owners keep today's instant return, so no digest moves.) This is the G3 slice. | Engine | `rules.py`, `gear.py`, `actions.yaml`, `config.yaml`, `tests/test_enhance_pickup.py`, `tests/playtest/scripted_playtest.py` | The slice script walks to the smithy in daytime, finds the smith, commissions, sleeps or waits, returns and collects. | T12. |
| T14 | **The CPU switch (G10).** The venue pass, `cpu` rules one kind at a time, the two old region writers call `set_zone`. | Engine | `locations.py`, `brood.py`, `rules.py`, `config.yaml` | The harness in days on three seeds before and after each kind. A kind that moves a metric more than the seed-to-seed noise is held back. | After G4 and G9. |
| T15 | **CPU rest moves to the inns (G10).** `adventuring.rest_at_guild` pays the inn's keeper, not the guild. | Engine | `adventuring.py`, `config.yaml`, tests | The guild's purse and the innkeepers' purses are checked on three seeds. The coin ledger balances. | T14. |

### 12.2 Front-end tasks

All start from the view shape in 8.4 and a JSON fixture. None of them waits for the engine.

| # | Task | Done when | Starts / goes live |
|---|---|---|---|
| F1 | **Clock and calendar.** Read the `time` block. Remove `clockOf`. Show "Day 4, 14:20, afternoon". | The page's clock equals the engine's on a fixture and live. No second implementation of the day. | Fixture after T1. Live after T2. |
| F2 | **Where you are.** The location header (region, site, place, "by the Axis River"). The people-here list, with a "crowd of about N" for people with no role who are not known. Exits: places, homes, zones, sites. Closed places say when they open. The home view. | Desktop and 375 px, keyboard. Empty and error states: nobody here, nothing open. | Fixture after T1. Live after T12. |
| F3 | **Travel.** Move buttons with their cost in game time, the trip bar, Stop, the encounter prompt into the combat window. | A trip can be started, watched and stopped by keyboard. | Fixture after T1. Live after T9, T11 and T12. |
| F4 | **Sleep and Wait.** A Sleep button with place, fee and wake time. A Wait menu ("until the smithy opens"). The asleep state. The fast-forward stops for what needs the player (W8). | A player can sleep at the inn and wake at 06:00. | Fixture after T1. Live after T10. |

### 12.3 Map tasks (Atlas)

| # | Task | Done when | Starts / goes live |
|---|---|---|---|
| M1 | **Land features on the topographic map.** River courses as lines through zone centres, feature labels at their anchors, a style by kind with a fallback, fog by anchor, `label_dim`. Draws as today for a world with no features. | `tests/test_topomap.py` passes with and without features. AA contrast holds. | Starts after T1 with hand-made `Feature` fixtures. Real data after T4. |
| M2 | **The settlement schematic** (W6, settlement scale): the places of a site as labelled buildings, from `world.sites` and `world.places`. | One site draws from real data. | After T5. |
| M3 | **Travel on the map.** Click or Enter on a zone or site to travel with its cost from `exits`; draw the current trip; fog from what the player knows. | A trip starts from the map and the list gives the same result. | After T9 and T12. |

### 12.4 What can run at once

```
T1 ──┬─ T2 ─────────────────────────────┐
     ├─ T3 ── T4 ── T5 ──┬─ T6 ──┬─ T9 ──┬─ T11
     └─ T8               ├─ T7   └─ T10  └─ T12 ── T13 ── (G4) ── T14 ── T15
F1 F2 F3 F4 and M1 start on fixtures once T1 has fixed the field names.
```

- **Day one:** T1 alone, then T2, T3 and T8 together.
- **The narrow point is T5** (it needs T3 and T4). Until it lands the engine cannot go on, and the map engineer's M2 waits.
- **After T6:** T7, T8, T9 and T10 are independent of each other (T9 and T10 both need T6; T11 needs T9).
- **Front end:** all four tasks begin before T5. F1 is the first to go live (T2).
- **Maps:** M1 begins at once on fixtures and needs only `Feature`'s fields. It is the only map task that does not wait for the engine.
- **Design:** the words in T3 are the longest pole outside the engine. The syllable lists, `avoid` list and home descriptions need review
  before T4's names are used in anything a player reads.

## 13. Open questions for Daryl

| # | Question | Recommendation |
|---|---|---|
| 1 | The world starts at midnight (beat 0 is 00:00 in `clockOf`). Everyone would start asleep, and the first minutes of play would have closed shops. | Start the clock at 06:00 (`location.start_hour`). The page must read the time from the API, because today it works the hour out itself. | We don't expect players to start a game from 0 but to run the simulation first and then get in. Reguardless we shoud have a 'sleep' button 
| 2 | Where do 650 people live? About 270 would sit in the capital's square, and 4 of 7 regions have no settlement. | Every person in a settled region lives in one of its settlements, weighted by size. Farmers and hunters work at that settlement's `outskirts`. Brood regions are open country. The player's view lists only people with a role or ones they have met, and shows the rest as "a crowd of about N". | We need to make places for them to live, we don't need specific buildings for each but we do need a place where a player might be able to go to speak to a specific NPC, perhaps we have their status as 'at home' and we have a generic home based on social class that loads so we don't need to create hundreds of homes. We'd only need to render it while the player is there.
| 3 | Is a small place count (about 100) right, and should places be named for flavour or for use? | Keep the plan as drafted, tune with the designer. Names are flavour only and never carry the keeper's name, which would go stale. | Size sounds right, and if possible lets name places organically based on a random nearby land feature (If we name a river axis river, the nearby town could be Axis, or axis town ect)
| 4 | Can a player die on the road? | No, through G3 (`road_death: false`). A beaten player wakes at the nearest gate at 1 hit point. Revisit after the slice is played. | For now no, but I do eventually want to include player character death. Because of the sim nature of the macro game they'd just be able to make a new one (I also eventually want to implement some kind of ressurection so we should hold onto dead player data during that sim)
| 5 | Do shops close at night? The slice then needs "wait until morning". | Yes: smithy, workshop, market, infirmary 08 to 18. The inn, the gate, the guild and the temple stay open. A closed place says when it opens. This is also the first reason for W8's "Wait". | Yes.
| 6 | Do companions travel with the player? | No in the slice. They are met at the dungeon mouth: companions need only be at the same site (scope `site`), not the same place. | Not yet.
| 7 | **"Commission a sword" has no engine path for a controlled character** (section 5.3). `commission_enhance` upgrades something the player owns. | For the slice, make the first service **enhance** (it exists, it has a client, a smith, a fee and a wait). Add "make to order" on the recipes as a second step with its own design. If Daryl wants the new-sword story first, that is a new feature: a client pays, a smith's `craft_*` makes the item for them, and it waits at the smithy. |
| 8 | Who gets the inn fee: the guild (as today) or an innkeeper? | The guild until G4, so the ledger code is unchanged. Then an innkeeper wage and a real inn service. | innkeeper
| 9 | Region `marrow` and `deepwood` touch on the grid but are not listed as neighbours. Zone travel will let a player walk between them; the region rules (rumours, `travel_trade`, defection) say they are not adjacent. | Do not fix now: fixing it changes CPU behaviour and the digests. Add the neighbour at G10 with the other CPU changes, or leave it. | lets leave it for now
| 10 | What does "100 cycles" mean for the bar now that a cycle is a beat? | Use days for G10 (3 days is 720 beats) so the slow clock runs. If 100 beats is meant, the bar does not test food, famine, levies or births at all. | lets use days and track days past, we'll need an in game calendar of some kind, down the line i want to introduce seasons but that's a much later idea
| 11 | Should travel cost be on the in-game clock (15 hours to the lair) or be cut down? | Keep real costs and use the time skip. The 151-beat trip costs the world about 7 s of compute. Cut the costs only if the skip feels slow. | Keep the real costs and use the time skip.

### 13.1 Decisions (Daryl, 2026-12-03) and where this document applies them

Daryl's answers are in the table above, in a column after the recommendations.

| # | Decision | Applied in |
|---|---|---|
| 1 | Players don't start at beat 0: the world is simulated first, then they join. **Add a Sleep action.** | `start_hour` is now `calendar.start_hour`, default 0, low priority (4.5, 6.8). Sleep at an inn or home until morning, beside Wait (6.6). |
| 2 | **People live somewhere, but homes are generic.** An "at home" status and a home kind by social class (a hovel, a cottage, a townhouse, a manor). Drawn only while a player visits. A player can go to a known person's home to speak to them. | No home places. `NPC.home` is a settlement site and `NPC.home_kind` a kind; the home place is a virtual id (3.3, 4.2, 4.8, 6.1, 6.7). `met` and `exits.homes` (8.4). Invariants I3, I5, I6. Tests `test_homes.py`. |
| 3 | About 100 places is right. **Names come from nearby land features**: a river named Axis gives "Axis", "Axis Town" or "Axisford". | Features, a name generator, `Site.feature`, `name: auto` and the map contract (4.7). Plan is about 85 places without homes (4.3). |
| 4 | No player death on the road for now. **Death comes later, with resurrection**, and a new character can be made. | `road_death: false` (4.5). Graves, never-pruned dead, safe character ids (6.9, I12, T8). |
| 5 | Shops close at night. | `hours` and `shift` (4.2). |
| 6 | Companions don't travel with the player yet. | Scope `site` for the dungeon party (8.4). |
| 7 | No answer. | Enhance is the first smithy service, with a pickup step (5.3, T13). "Make to order" is a separate feature with its own design. |
| 8 | **The inn fee goes to an innkeeper**, not the guild. | The fee is a `money.transfer` from the sleeper to the inn's keeper (6.6). CPU rest still pays the guild until G10 (T15). |
| 9 | Leave the marrow and deepwood neighbour mismatch. | Not touched. Zone travel can cross it; region rules do not (no validation check). |
| 10 | **Use days for the balance bar, and keep an in-game calendar** (days passed). Seasons much later. | `schedule.Calendar`, `days_passed`, `seasons: []` reserved (6.8); the harness reports days (11, T2). |
| 11 | Keep real travel costs and use the time skip. | 7.1. |

### 13.2 New questions from the revision

| # | Question | Recommendation |
|---|---|---|
| 1 | **Map v2.** Rivers are scattered terrain patches, so a "river" is a few joined pools and an invented course. Real connected rivers need terrain generated from courses, which changes yields, stock and famine and moves every digest. | Not now. Ship features derived from terrain (4.7). Revisit after G10 as its own milestone with a balance run. The `Feature` data does not change, so the map code does not. |
| 2 | **Authored settlement names.** The demo's settlements (Capital, Ashford, Lowmere, Millbrook, ...) are not from features. Auto-naming them changes event text and the 30-beat digest. | Keep them. Use `name: auto` for new worlds and generated settlements. Switch the demo later if wanted, with a deliberate digest re-record. |
| 3 | **Who is "known"** for visiting a home? The knowledge model (W3) does not exist. | `met`: people the character has shared a place with. W3 replaces it with a fuller model and keeps the field as the source for "people met". Rumours and introductions add to it later. |
| 4 | **How many days should the balance bar run?** 3 days is 720 beats and about 4 slow ticks. | 3 days on `alpha`, `beta`, `gamma` for every G10 step, and 10 days once before G10 closes. Tell the harness owner. |
| 5 | **Does sleeping fully restore hit points and mana?** `rest_at_guild` does. A player can then heal for one coin a night. | Yes for the slice, since it matches the guild. Add a fee scale or a limit (once a day) only if the playtest shows abuse. |
| 6 | **Can a player sleep in a place that is not an inn or their own home?** (a camp, a friend's house, the guild) | No in the slice. Camp kits and friends' homes come with later content. |
| 7 | **A visit to a home when the owner is out.** The design says "no one answers". Should the player learn where they are? | No. They must ask around or find them. It gives knowledge (W3) something to do. |
| 8 | **A character taken up with `claim`** has a home and can sleep there; a created one has none and always pays an inn. | Keep. Buying a home is a good later goal. |

## 14. Things in the current code that look wrong

Found while reading. None of these is fixed by this document.

| # | What | Where | Verified |
|---|---|---|---|
| 1 | **A destroyed settlement deletes its purse.** `del world.settlements[spot.id]` removes the account, and `money.total_coin` sums settlement purses, so coin leaves the world with no `burn` record. It needs a governor who dies with no candidate in the realm, so it is rare. | `succession._settlement_governors`, `money.total_coin` | Read, not run. |
| 2 | **A player's coin is spent by CPU trade.** `pay_from_locals` takes pro rata from every human with coin in the region, controlled people included. `schedule.shielded` covers only levies and famine, and a player still pays rent and tax (`treasury.living_costs`). | `money.humans_with_coin`, `rules` `earn` | Read, not measured. |
| 3 | A saved world carries its own `Content` and `settings`. Loading a save in a new build uses the old rules in `world.settings` and `world.content`, while `run_cycle(world, content)` takes the new content as a parameter. Two sets of rules in one run. | `saves.load`, `model.World.content` | Read. The test passes the same content, so it does not show it. |
| 4 | `log_off` allows a log off "in a town" anywhere in a region that has a settlement. | `playerchar.log_off` | Read. |
| 5 | The legacy commission (`deliver`, `collect`) is for `world.players`, not controlled characters. | `cycle._deliver`, `cycle._collect` | Read. |
| 6 | `gear_in_region` is a valid target kind that crashes if used. | `content.TARGET_KINDS`, `agents._candidate_targets` | Read. |
| 7 | `World.released_players` is declared twice. | `model.py` | Read. |
| 8 | `wild.yaml` says "Not yet read by the loader". It is read. A wild creature has no stats, abilities or kind on the `NPC`. | `content/wild.yaml`, `wild.spawn_wild` | Read. |
| 9 | `docs/PROJECT_REFERENCE.md` lists 8 target kinds. The code has 13. | docs | Read. |
| 10 | The page's clock is a second implementation of the engine's day. | `player_page.html` `clockOf`, `session.time_units` | Read. |
| 11 | No test checks that `slow_every` is a multiple of `action_every`. | `schedule.py` | Read. |
| 12 | No enchanter exists in the starting world, so `commission_enchant` can never run until someone trains into the class. | `config.yaml` `gear.enchantment.enchanters`, demo world classes | Measured. |
| 13 | **A new player character's id can be reused.** `session.create_character` names it `f"{player_id}-character-{len(world.dead) + len(world.npcs)}"`, and `creation.make_into` refuses only an id already in `world.npcs`, not in `world.dead`. `len(world.npcs)` falls when raiders scatter (`raids.spawn_and_expire` moves them to `world.scattered`), so the sum can come back to an earlier value. A new character could then share an id with a dead one. That breaks resurrection (6.9). | `session.create_character`, `creation.make_into`, `raids.spawn_and_expire` | Read, not reproduced. Raids are off in the shipped config (`raids.chance: 0.0`), so it needs raids on, or another way for the count to fall. |
| 14 | **The map's rivers are scattered patches.** Terrain is drawn zone by zone from weights, so river zones form no courses (measured: the biggest patch is 3 to 5 zones on four seeds), and `topomap.py` draws each as a pool. | `economy.generate`, `topomap.TERRAIN` | Measured. |

## 15. What I did not verify

- I did not run the test suite, the studio, the player page or a browser. I did not run a long simulation. The suite was running
  elsewhere while this was revised.
- The pass cost (0.83 ms) is from a simplified copy of the pass, before homes were made virtual and before the home-kind lookup was
  added. Beat cost is from a real run of 244 beats. Nothing about feature building was timed.
- **Feature counts** (4.7) are from a throwaway script that did the component and linking part only, on four seeds. It did not build
  lakes, river courses, names, titles or `Site.feature`. The claim "every settlement is within 4 zones of a named feature" is from
  that script, with those first-guess minimum sizes and a link gap of 3.
- **Home kind counts** (348 cottages, 242 hovels, 54 townhouses, 3 manors) are from a script that applied the rules to the demo
  world. The rules are mine, and the caste and tier read from `classes.yaml`, not checked for every class by eye.
- The syllable lists in 4.7 are a starting set I wrote. I did not generate names from them, check them for clashes with real names,
  or check how they sound. A designer must review them and fill `avoid`.
- I read `topomap.py` (its docstring, `TERRAIN`, `build_heights`, the water and marker code) but not all of its 865 lines or
  `tests/test_topomap.py`. What the renderer needs (4.7) is from that reading, not from Atlas. Atlas should confirm the contract.
- The travel table (7.1) uses first-guess terrain costs. The encounter chances, hours, plan counts and weights are first guesses.
- I counted `.region` reads and writes with grep. I did not run a type check or the suite to show nothing else touches them. Tests that
  assign `region` were counted, not run.
- That `EXPECTED_PYPY_312` does not move is a design claim. It holds only if the build keeps to the rules in 9.1, and in particular
  keeps authored settlement names.
- The v1-save migration (9.2) is designed, not tried. I have not made a v1 fixture.
- I did not check `designer.py` and `codex.py` for `region`: neither reads an NPC's region in the lines I searched (`report.py` was
  checked and reads other objects' regions).
- Whether `content_staging/` is meant to track `content/` file for file. I assumed it is.
- The balance effect of any scope at G10, and of moving the CPU rest to the inns, is unknown. It is the point of doing them one at
  a time.
- Resurrection itself is not designed. 6.9 only says what data to keep.

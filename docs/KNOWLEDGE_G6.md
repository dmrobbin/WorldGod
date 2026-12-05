# G6: knowledge, and hiding the simulation (audit and proposal)

Status: proposal, nothing built. Written by Thane (back end) on 2026-12-05. Every claim below comes from reading the code
(`playerview.py`, `session.py`, `studio.py`, `seat.py`, `combat.py`, `refusals.py`, `locations.py`, `playermap.py`, `topomap.py`,
`rumours.py`, `dungeon_choices.py`, `starter.py`, and the page scripts in `src/worldgod/player/`). I did not run the live studio
for this audit, so every "leak" marked *(read, not reproduced)* is from the code and should get a reproducing test in slice S0
before it is fixed. I did not read every event template in `content/`; that is called out in S0.

The rule from the plan: **the play page shows only what the character knows.** Your own numbers stay fully visible (Daryl,
2026-12-03). Everything else becomes words, or is hidden, or is only learned in play. The god's view is a debug switch.

Determinism: all of this is a view layer. No slice below changes world state or draws from the RNG for a non-player, so the
digests (`a67836ae03222574`, `4e3a4128ab1b147e`, `e4ab02a417e052b9`) must not move. Each slice's definition of done includes
re-checking them. The one place state is written (slice S5, new knowledge fields) writes only for a controlled person, in the
same way `locations.note_met` already does.

---

## Decisions (Daryl, 2026-12-05)

All ten recommendations in section 6 are approved as written:

1. Foe health in a fight is a bar and a word; exact numbers only for you and your party.
2. A dungeon shows its rank letter plus a phrase; the float goes.
3. The character gets a one-phrase "look" for people they are standing with, never a number.
4. Home-region settlements stay known from the start; dungeons, wilderness and other regions are learned by going or being told (slice S5).
5. Companions are met people plus a guild roster (name, class, rank).
6. News from elsewhere arrives only as delayed rumours at the inn or board (slice S6).
7. Other classes' skill trees stay visible to everyone.
8. The god view is a `--god` server flag, off by default, independent of World mode.
9. "Power" and "might" stay visible and unchanged as own numbers.
10. Map grid labels (like "C4") replace raw zone ids.

Build order: S0 to S4 first, then a checkpoint before S5 and S6 (they change the first hour).

---

## 1. The most important finding

**Hiding on the page is not hiding.** The play page and the studio are served by the same server on the same origin, with no
login, and every endpoint takes `?player=<id>`. Anything an `/api/player/*` endpoint sends, and anything in
`/api/session/state`, `/factions` and `/reports/*`, is one `fetch` away from any player with the browser dev tools open.
So "hidden" has to mean **not in the JSON the player endpoints send**, enforced on the server, with a test that fails if a
forbidden field appears. Changing what the JavaScript prints is not enough, and it is the cheaper half of the work.

Second finding: most of the page's raw exposure is in a small number of places (section 3). The page itself is already fairly
disciplined (people you have not met are "a crowd of about N", fog exists, ids are mostly names). The bigger leaks are in the
JSON the page ignores.

---

## 2. Audit, endpoint by endpoint

Columns: **Field**, **Could the character know it?** (Yes / Partly / No), **Verdict** (keep, words, hide, fix).
"Own" means it is the character's own number: kept in full by decision.

### 2.1 `GET /api/player/state` (`session.player_view`)

| Field | Could they know it? | Verdict |
|---|---|---|
| `cycle`, `time`, `mode` | Time: yes (a clock). `cycle` is the beat counter. `mode` is the designer's switch. | keep `time`; `cycle` fine; `mode` goes to the god block |
| `character.{id,name,cls,level,region,power,wealth}` | Own. `id` and `region` are ids, not words. | keep numbers; `region` should carry the region's name (the page should never print the id) |
| `numbers.*` (hp, mp, xp, level, rank, power, coin, consumables, six stats, attack, armour, ward, speed, resistances, combat incl. `might`) | Own. | keep, all of it |
| `equipment[]` (piece, bonus) | Own. | keep |
| `pending_levy.{amount,due,estimate}` | Own obligation. The `estimate` is computed from other humans' coin (`humans_with_coin`), so it is a small view into other people's wealth. | keep the amount and due time; present `estimate` as a figure the Crown posts, not a sum of purses (low risk, note only) |
| `location.time/region/zone/site/place` | Yes. `zone.x`/`zone.y` are raw map coordinates. | keep names; coordinates are used only to draw; do not print them (see L8) |
| `location.here[]` (id, name, role, known, services) | Named only if staff or met (`_here`): plausible. `role` is the class id with underscores removed. `id` is an NPC id. | keep; `id` stays as a handle for actions but is never shown; role becomes an in-fiction label for met people |
| `location.crowd` | Yes ("a crowd of about N, not known to you"). | keep |
| `location.exits.*` (places, sites, zones, homes, beats, `can`/why-not) | Sites: only the ones the character knows (`known_sites`). Zones: ids like `z-3-4` shown as "zone 3-4" on two screens. | keep; zone ids become names or a map-grid label (L8) |
| `location.actions`, `trip`, `shift`, `party`, `asleep` | Own state. `party[]` companions: you know who follows you. | keep |
| `menu[]` (action, label, target, eligible, reason, verb, time, cost, missing, next_step) | `target` is a raw NPC id. The page turns it into a name only when the person is in `location.here`, otherwise it prints the id (the known bug in the plan). `reason` is mostly fine ("not enough gold", "they are not here"). | **fix**: server sends `target_name` (and the page never falls back to an id) |
| `queued`, `prompts`, `entering` | Own. | keep |
| `last_cycle.{cycle,events[]}` | Own events only (filtered by actor in `_last_cycle_for`). The row carries `kind` and `category`, and the page prints `(kind)` after every line. | keep text; stop printing the `kind` tag (machinery) |

### 2.2 `GET /api/player/dungeons` (`session.dungeon_options`)

| Field | Could they know it? | Verdict |
|---|---|---|
| `dungeons[].name, where, theme, rank, site, here, can_enter, why_not, missing, next_step, time, party` | Yes: this is what the board and the inn tell them, filtered by `known_to`. | keep |
| `dungeons[].strength` (float, 2 decimals) | **No.** A designer's number. The page prints it ("Goblin Warren · strength 0.42"). | **words** (section 4.1); the float goes to the god block |
| `companions[]` (id, name, cls, follows, here, coming, arrives_in) | **Partly.** It lists every combat-caste NPC in the region, met or not, by name and class (`o.region == person.region and caste == "combat"`). The Dungeons screen shows them as people you can pick. A new character can name strangers. | **fix**: list only people the character has met, plus a guild roster (name, class, rank) *(read, not reproduced)* |
| `followers[]` | Own party. | keep |
| `party.{min,max,have,ok,label,missing,next_step}`, `choices` | Yes (guild rule, own party). | keep |
| `missing`, `next_step` (when nothing is known) | Yes: says where to hear of one. | keep |

### 2.3 `GET /api/player/rooms` (`session.run_view`)

The character's own last run. `dungeon`, `theme`, `cycle`, `outcome`, `members` (names), and per room `kind/label/outcome/fight.foe/fight.rounds/chests/camp/damage/coin/party_hp/can_retreat`.

| Field | Could they know it? | Verdict |
|---|---|---|
| Rooms already passed, outcome, own coin and damage, party HP | Yes, they lived it. | keep |
| `members` (names) | Yes. | keep |
| `can_retreat` / "(no retreat here)" | Yes for rooms already passed. It is only sent for the run they entered. | keep, but never send rooms not yet reached (check: a run in progress still lists only reached rooms, `rooms.append` happens as rooms resolve; confirm in S0) |

### 2.4 `GET /api/combat/state` (`session.combat_view`, `seat.py`)

| Field | Could they know it? | Verdict |
|---|---|---|
| Turn, round, `order` (name, side), `targets` (key, name) | Yes: you see who is in the fight and the order they act in. | keep |
| `fighters[]`: for foes `hp`, `max_hp` | **Partly.** You can see a foe is hurt. The exact figure is the simulation's. The page prints `hp / max_hp` and draws a bar for foes, same as for your party. | **words** for foes (section 4.2), numbers kept for you and your party |
| `fighters[].potions` for foes | **No.** How many potions a foe carries. | hide |
| `abilities[]`, `options` | Own. | keep |
| room prompt (`label`, `question`, `options`) | Yes. | keep |
| combat log lines | The page prints the damage dealt and taken. Damage you deal and take is visible in play. | keep |

### 2.5 `GET /api/player/tree`, `/api/skills/browse` (`tree_view`, `skill_browse`)

| Field | Could they know it? | Verdict |
|---|---|---|
| Spine and class branch with what is learned and what is locked ("needs strength 12", "needs skill X") | Own growth, and the game's rules. The locked text tells the player what to do. | keep |
| Other classes' full trees via browse | This is a catalogue of the game's rules. Knowing what a class could become is spoiler-ish but not a simulation number. | keep for now; one of Daryl's questions (Q7) |

### 2.6 `GET /api/player/map` (`session.map_view`, `playermap.view`)

| Field | Could they know it? | Verdict |
|---|---|---|
| `svg`, fog by known zones | Fogged: known zones are the whole home region, every zone of a site you know, your zone and its neighbours. | keep the approach; see the gap below |
| `places[]` kind `dungeon`: name, rank, `status` (open/cleared/collapsed), `zone_name` | **Partly, with a leak.** `topomap._sites` draws a dungeon when its **zone** is known. The home region's zones are all known from the start, so **every dungeon in the home region is drawn, with its name, rank and status, whether or not word of it has reached the character** (`known_to` is not checked). The Dungeons screen hides them; the map does not. `can_go` is false for them, but the row and the marker are still there *(read, not reproduced)* | **fix**: a dungeon is drawn only if `known_to` |
| `places[]` settlements, `features[]` | Yes. | keep |
| `x`, `y`, `sx`, `sy` | Drawing data. | keep (not printed) |
| `route`, `beats`, `time` | Yes. | keep |

### 2.7 `GET /api/player/travel` (`studio.travel_view`)

`here`, `asleep`, `wakes`, `trip`, `exits` (only the known), `sleep` options, `queued`, `minutes_per_beat`. All plausible and own. `minutes_per_beat` is the clock's scale: harmless. **keep.**

### 2.8 `GET /api/player/claimable`

Unclaimed humans in the whole realm by `id`, `name`, `cls`, `region` (id). This is the "take someone up" screen. It is character selection, not play, so showing a roster is acceptable. **keep the roster, show the region's name and not its id.**

### 2.9 `GET /api/player/options` (character creation)

Class list for a new character. Game rules, not the sim. **keep.**

### 2.10 Action answers: `POST /api/player/interact`, `/skip`, `/enter`, `/party`, `/move`, `/sleep`

| Field | Could they know it? | Verdict |
|---|---|---|
| `events[]` of your own actions | Yes, mostly. | keep |
| **The god's line "{god} makes a {theme} at {region} (rank F, spend 1.2)."** | **No.** It is the god's spend. It is appended to the world's events the first time the board or inn is read for a newcomer (`starter.ensure_for`). `session.interact` returns `_event_rows(world, made)` where `made = world.events[start:]` (`cycle.apply_instant`), and also extends the history's last-cycle events, so it reaches the action log on the page *(read, not reproduced)*. `skip` filters events to "the caller's story" and should be re-checked. | **fix**: events carry an audience (see 5.3); this one is not the player's |
| `rows[].who`, `actor` | Names and ids of whoever acted. For non-actor events the row can name other people. | keep only rows that are the player's story |
| `kind`, `category` per row | Machinery labels. | not printed; hide from the player's rows |

### 2.11 Global answers the page can reach but does not use

These do not reach the screen today, but they are reachable by hand, which is the point of section 1.

| Endpoint | What it exposes | Verdict |
|---|---|---|
| `GET /api/session/state` (`session.state`) | the whole `history`: every cycle with every event of everyone in the world, `changes` lines, `overview` (realm score to 0.1, per-faction power and **treasury**, goddesses' power, population, fallen, the world map SVG), `seed`, `scenario` | god-only |
| `POST /api/session/advance` | the same events and overview, for the cycles it ran. The play page's "Next beat" button calls it and reads only `last_seconds` and `to_cycle` | god-only (and the button is a World-mode control) |
| `GET /factions`, `/reports/*`, `/api/session/units`, `/api/session/progress` | studio pages and reports | god-only |
| `GET /api/combat/state`, `/api/player/*` with another `?player=` | another player's view | out of scope (single local user today); revisit if more than one human plays |

### 2.12 Smaller items

- **L8, raw ids as names.** `WG.personName` falls back to the id; zone ids are printed ("Open country · z-3-4", "zone 3-4"); the menu target is an id. All on the page today.
- `here[].known` and met people's `role`: you can see what someone does for a living. Plausible. Their **level, power, coin and traits are not sent**, which is correct, and must stay so.
- Service `price` and `time`: plausible (prices seen). Provider `name` and `present`: plausible.
- Other people's **drives, decision scores, hidden traits, coin**: not sent by any player endpoint today. Good. They exist in the god endpoints only. The contract test (S0) is to keep it that way.
- Own `character.power` is shown. Per Daryl's decision own numbers stay, including "Power" and "might", even though both are simulation flavoured (Q9).

---

## 3. Leak register (what to fix, ranked)

| # | Leak | Where | Seen on the page today? |
|---|---|---|---|
| L1 | Dungeon strength as a float ("strength 0.42") | `dungeon_options`, `screen_dungeons.js` | **Yes** |
| L2 | The god's spend: "makes a ... (rank F, spend 1.2)" in the action log | `starter.ensure_for` event via `interact`/history | **Yes**, on the first board or inn read of a newcomer *(read, not reproduced)* |
| L3 | Foe HP as exact `hp / max_hp` and a bar; foe potion count in the JSON | `seat.choose` fighters, `screen_combat.js` | **Yes** (HP), no (potions) |
| L4 | Raw ids shown as names: menu targets for people not in `here`, zone ids | `agents.player_menu`, `WG.personName`, `screen_main.js`, `screen_travel.js` | **Yes** |
| L5 | Strangers listed as party candidates (all combat-caste people in the region, by name and class) | `dungeon_options.companions` | **Yes** (Dungeons screen) *(read, not reproduced)* |
| L6 | Undiscovered dungeons drawn on the map (name, rank, status) because their zone is known | `topomap._sites` via `playermap` | **Yes** *(read, not reproduced)* |
| L7 | The `(kind)` tag after every log line ("(dungeon)", "(wild)") | `shell.js` | **Yes**, a machinery label |
| L8 | Raw map coordinates and zone ids printed | `screen_main.js`, `screen_travel.js` | **Yes** |
| L9 | The whole-world event stream, factions' power and treasury, realm score, goddesses' power | `session.state`, `advance`, `/factions`, `/reports` | No, API only |
| L10 | `pending_levy.estimate` built from other humans' coin | `playerview.pending_levy` | Shown as an estimate for their own levy; low |
| L11 | `character.region` and `claimable[].region` as ids | `player_view`, `claimable` | Printed in the roster |

Not leaks today, kept by test: other people's level, power, coin, hidden traits, drives, scores. No player endpoint sends them.

---

## 4. What the character knows today, and the gaps

### 4.1 The mechanisms

| Mechanism | Where | What it does |
|---|---|---|
| `person.met` | `locations.note_met` | Everyone they have stood with (in a crowd of more than `MEET_LIMIT`, only the place's own staff). Named in `here`, and their homes become known sites. |
| `person.known_sites` | `locations.note_met`, `rumours.hear` | Sites they have stood in, and sites the board or inn told them about. |
| `locations.known_sites()` | `locations.py` | The union: known_sites, met people's homes, **every settlement in the home region**, and open dungeons whose `known` regions include the home region. Used for exits and travel. Its own docstring says the "knowledge model (W3) replaces this". |
| `Dungeon.known` | `dungeon.py`, strategic tick | A list of regions. Word spreads one region per strategic tick. |
| `dungeon_choices.known_to` | `dungeon_choices.py` | A dungeon is known to a person if their region is in `known` or `dungeon:<id>` is in their `known_sites`. |
| Rumours | `rumours.hear` | The board lists up to 5 dungeons (rank, party size, how far), the inn up to 2. It adds them to `known_sites` and reserves the first one at their rank. Starter dungeons (`known=[]`) are told only this way. |
| Map fog | `playermap.known_zones` | Known zones = the whole home region + the zone of every known site + the zone they stand in and its neighbours. |

### 4.2 The gaps

1. **The home region is known whole, from minute one.** Every settlement, and (L6) every dungeon zone on the map. Exploration has no meaning inside the home region.
2. **Knowledge is binary and about places only.** Nothing is known about *things*: foes (what a goblin is like), people beyond "met" (heard of vs seen vs known well), prices beyond what you have asked, how dangerous a road is.
3. **No "told by a person".** Only the board and the inn tell. A met person never passes anything on. There is no book or map to read.
4. **No news from elsewhere.** The character never learns of raids, falls or successes in other places, except through nothing at all (their log is own events only). That is correct for secrecy but leaves the world feeling silent. This is a content gap, not a leak.
5. **No memory of foes.** After a fight the game forgets that you fought goblins. Nothing lets the second fight feel different from the first.
6. **`known_to` is region-wide for spread rumours.** Everyone in the region "knows" the dungeon at once, with no per-person delay or chance.
7. **Names are the only identity.** Raw ids leak where a name is missing (L4).

---

## 5. Proposal

### 5.1 Numbers become words

All bands live in `content/config.yaml` under a new `knowledge:` section (never in code), so a designer tunes the words and the
cut points, and a test checks the boundaries. The functions are pure views of values the world already holds.

**Dungeon difficulty (replaces L1).** The rank letter stays: the guild posts it. The float becomes a short phrase, computed from
the dungeon's rank against the character's own rank, and its place in its rank's band. The bands are the ones the rank ladder
already defines (`ranks.strength_floor`: F 0, E 1.0, D 2.1, C 3.25, B 4.75, A 6.6), so the words stay true to the balance
the bar tests use: "a rank-D dungeon is built so that a level-12 party with iron clears it about half the time."

| Relative to the character's rank | Position in the dungeon's band | Phrase |
|---|---|---|
| two or more ranks below | any | "Well below your rank: little danger" |
| one rank below | any | "Below your rank: an easy one" |
| same rank | lowest third | "An easy fight for your rank" |
| same rank | middle third | "A fair fight for your rank" |
| same rank | top third | "A hard fight for your rank" |
| one rank above | any | "Above your rank: dangerous" |
| two or more above | any | "Far beyond your rank: you would not come back" |

So 0.42 at rank F (band 0 to 1.0, lowest third is 0 to 0.33, middle 0.33 to 0.67) reads "A fair fight for your rank" for an F
character. Rank-above entries are already refused by `why_not`; the phrase explains why. The lair's strength 12 reads "Far
beyond your rank" to everyone: correct.

**Other people (a "look", never a number).** Shown only for people the character is standing with, as one phrase, from the ratio
`other.power / own.power`:

| Ratio | Phrase |
|---|---|
| under 0.5 | "looks much weaker than you" |
| 0.5 to 0.8 | "looks weaker than you" |
| 0.8 to 1.25 | "looks about your match" |
| 1.25 to 2 | "looks stronger than you" |
| 2 to 4 | "looks much stronger than you" |
| over 4 | "looks far beyond you" |

Never shown for people only heard of. The numbers (power, level, coin, traits, drives) stay out of every player endpoint.

**Foe health in a fight (replaces L3).** A bar stays (the fraction is visible), and the number becomes a word:

| Fraction left | Word |
|---|---|
| above 75% | "unhurt" |
| 40 to 75% | "hurt" |
| 15 to 40% | "bloodied" |
| under 15% | "near death" |

Your own and your party's numbers stay exact (they are yours). A foe's `max_hp` and `potions` are not sent.

**The realm and the factions (nothing on the page today).** Never numbers. Realm score becomes one line in words ("The roads
are dangerous; the Crown's patrols are thin"), from bands on the pressure score, and only as something the character can hear
(a notice, an innkeeper's line), not a panel. Faction power and treasury are hidden outright. Goddess power is hidden.

**Hidden entirely:** drives, decision scores, the god's spend and strength figures, foe potions, realm score, treasuries, every
other person's level, coin, power number and traits, `seed`, `scenario`, `mode`, and the beat counter beyond the clock.

**Kept in full (own numbers):** everything in `numbers`, `equipment`, own HP/MP/XP, stats, attack and armour, coin, own skills.

### 5.2 How knowledge grows (seen, told, read)

Three channels, one rule: *a fact enters the character's knowledge only through something that happened to them, and the view
shows only what has entered.*

- **Seen.** Standing in a place or zone (today, for sites: `known_sites`). Extend to **zones visited**: the fog becomes "where
  you have been, plus a step beyond", not the whole home region. Meeting a person (today, `met`). A new **bestiary**: after a
  foe kind has been fought, the character knows its name and how it fights, and the word for it ("a pack hunter") and the
  band phrase for "how tough compared with you". Fighting more of them sharpens it.
- **Told.** The board and inn (today). Add: a person you have met can tell you a site, a person, or a price when you talk to
  them (a new menu verb "Ask about ..."), with the knowledge the *teller* has. Told knowledge starts as *heard of*, not *seen*:
  a heard-of dungeon is named with its rank and direction and nothing else.
- **Read.** New and small: a few readable things (a guild notice that stays in your pack, a map scrap that reveals a zone, a
  field guide that opens a bestiary entry). These are items, so they ride on the item system that exists.

Three levels of knowing a thing: **heard of** (name and rank), **seen** (the band phrase and the place on the map), **known
well** (exact things the character has measured themselves, like their own run results). Only the first two apply to others.

Each level is a plain list on the person (`known_sites` already; add `known_zones`, `bestiary`), written only for controlled
people. That is what keeps the digests where they are.

### 5.3 How the god view works

- **A server flag, off by default.** `studio.py --god` (and `WORLDGOD_GOD=1`), shown in the studio header as "God view: on".
  Reading the flag is the only thing the player endpoints do differently.
- **Hidden fields move, they are not deleted.** Each answer builder keeps its raw data but takes a `god: bool = False`
  argument; the raw fields (strength float, foe `max_hp` and potions, ids, power, spend) appear in a `god: {...}` block of the
  same answer **only when the flag is on**. The studio (the page at `/`) keeps working as the designer's tool because it uses
  the global endpoints, which are unchanged and are by definition god-only.
- **The play page gets a debug drawer when the flag is on.** One panel that prints the `god` block of whatever screen is open.
  With the flag off the drawer does not exist and the endpoints send no `god` block.
- **Not tied to World mode.** Mode is about time (does the world wait for the player). The god switch is about knowledge. A
  designer wants adventure mode *and* the god's view at once, which is exactly the playtest. Keeping them separate also means
  World mode alone does not leak.
- **Global endpoints (`/api/session/state`, `/factions`, `/reports/*`)** stay as they are while the studio is a local designer
  tool. If the game is ever served to anyone but Daryl, those are put behind the flag too (one decorator). That is a one-line
  change and the contract test will already be there to prove it.

### 5.4 Slices, in build order

Back end builds the data and endpoints; the page changes are small and belong to the front-end engineer (the plan lists "the page
side of W3" as theirs). Each slice ends with the full suite and the three digests unchanged.

| Slice | What | Size | Risk |
|---|---|---|---|
| **S0 Contract and reproductions** | A test that walks the JSON of every player endpoint and fails on forbidden keys (`strength`, `treasury`, `realm_score`, `drives`, `spend`, `potions` on foes, another person's `power`/`level`/`wealth`) and on raw-id-shaped text. Reproduce L2, L5 and L6 as failing tests (xfail until fixed). Scan every event template for numbers about other people. No behaviour change. | small | none |
| **S1 God switch** | `--god` flag, the `god` block, the page's debug drawer. Done **before** anything is hidden so Daryl never loses his view. | small | the page needs one panel; flag plumbing is one place |
| **S2 The easy leaks** | L1 (strength to the phrase), L2 (events carry an audience; the god's line is not the player's), L4 (server sends `target_name`; zone ids become names or a grid label), L5 (companions: met people plus a guild roster), L6 (map draws a dungeon only if `known_to`), L7 (no `kind` tag), L11 (names for regions). | medium | the page prints `strength` and the `kind` tag today, so page and back end change together; a handful of existing tests that assert on `strength` or on the raw menu target move to the `god` block |
| **S3 The fight** | L3: foe HP to a word with a bar, `max_hp` and potions out of the player's view. | small | the combat screen binds to `hp`/`max_hp` for every fighter; it needs to treat the two sides differently. This is the screen with the most live play; test it in a real fight |
| **S4 Others, and the world in words** | The "look" phrase for people you are with; in-fiction role labels; realm-score band words as a line the character can hear (a notice or inn line). | medium | content: the bands and the words need Daryl's eye; wording in config, not code |
| **S5 Knowledge grows** | New `known_zones` (the fog stops being "the whole home region") and `bestiary`; the "Ask about ..." verb; readable items. Writes only for controlled people. | large | **changes the first hour**: less is known at the start, so exploration, guild boards and inn talk must carry the player. Save format gets new fields (a migration for `saves/`). The riskiest slice for feel, so it is last and behind its own switch |
| **S6 News from elsewhere** | A rumour channel for events in other places: delayed, one line, no numbers ("Word is a patrol was lost on the north road"). | medium | content-heavy; depends on S5's "heard of" level |

Order matters: S0 and S1 first (so the safety net and the designer's view exist), S2 and S3 (the visible leaks), then the
design-heavy S4 to S6.

### 5.5 Digest safety

- Every slice is a read of the world, except S5 which writes knowledge fields for a controlled person only, from the same
  places `note_met` writes today (it is already gated on `n.controlled_by`).
- The starter dungeon's god line (L2): the *event stays in the world's stream*; it only stops being delivered to the player
  as their own story. Changing the stream would move the playtest digests; changing who is shown it does not.
- Words are computed from values the world already holds. No band function draws from an RNG.
- Each slice's done-check: the three digests, `test_determinism`, and the full suite.

---

## 6. Questions only Daryl can answer

Each with my recommendation, so a plain "yes to all" is a fine answer.

1. **Foe health in a fight: bar and word, or exact numbers?** Recommend bar plus word ("hurt", "bloodied"), exact numbers only for you and your party. Exact foe HP is the machinery; a bar still lets you aim at the weak one. A later perk (a skill, a bestiary entry) can unlock exact numbers if you want a reward for studying foes.
2. **Dungeon difficulty: rank letter plus a phrase, or the phrase alone?** Recommend keep the rank letter (the guild posts it, it gates entry, it is already on the board) and add the phrase beneath it. The float goes.
3. **Should the character get a "feel" for other people's strength?** Recommend yes, one phrase, only for people you are standing with ("looks stronger than you"), never for people you have only heard of, never a number. It is the plan's own wording.
4. **Should the whole home region be known from the start?** Today it is. Recommend settlements of the home region stay known (so the first hour is not lost), but dungeons, wilderness and other regions are learned by going or being told. This is the S5 change and the one most likely to change how the first hour feels, so I would like your decision before I build it.
5. **Companions: strangers or only people you have met?** Recommend met people, plus a guild roster at the hall (name, class and rank only, no stats). That keeps "find a party" a real action and removes L5.
6. **News from elsewhere: should the character ever hear about events in other places?** Recommend yes, but only as rumours at the inn or board, delayed, one line, no numbers (S6). Without it the world feels silent now that the log is the character's own story only.
7. **Other classes' trees (`/api/skills/browse`): visible to everyone, or only after you meet a trainer of that class?** Recommend visible, as today: it is the game's rulebook and helps a new player plan. Your call if you want discovery of class lines to be part of play.
8. **The god view: a server flag, off by default, independent of World mode?** Recommend yes. A `--god` flag on the studio and a debug drawer on the play page; off for anyone testing the real game.
9. **"Power" and "might" are simulation-flavoured, but they are your own numbers.** Recommend keep them visible and unchanged, as you decided. Say so if you want them renamed (for example "Combat rating") so the word does not suggest a hidden figure.
10. **Raw map coordinates and zone ids: letters and numbers like "C4" on the map, or names only?** Recommend a map grid label ("C4") beside names where a place has none, since the map is drawn on a grid already, and never a raw id.


---

## 7. Build notes (S0 to S4, 2026-12-05)

Built in order; S5 and S6 followed the checkpoint (section 8). Tests: `tests/test_knowledge.py`.

- **S0.** The contract test walks every player answer for the simulation's keys and for another person's `power`/`wealth`, and reproduced L1, L2, L3, L5 and L6 before they were fixed. It also turned up a leak not in section 3 (L12): `studio.travel_view` listed every site in the world, including dungeons nobody had told the character of, and `queue_move` accepted any site id.
- **S1.** `knowledge.py` holds the switch (`knowledge.god()`, `set_god`); `studio.py --god` (or `WORLDGOD_GOD=1`) turns it on. Off by default, independent of mode. With it on, an answer carries a `god` key: the player state (seed, scenario, archetype, drives, realm overview without the map), each dungeon (strength, id, zone, regions that know it, spend) and each fight (every fighter's exact numbers). The play page shows it in a drawer ("God view (debug)") that stays hidden when no answer has the key.
- **S2.** L1 (`strength` is now `feel`, a phrase from `content/config.yaml` `knowledge.difficulty`), L2 (`interact` and `set_party` return only the character's own story; the world's stream and the history keep the god's line), L4 (menu entries carry `target_name`; the page never falls back to an id), L5 (`companions` are people met, people with them, and the guild roster while standing in a guild hall, each with a rank; `set_party` refuses strangers; whoever stands where they stand also counts as known), L6 (the map draws a dungeon only if word of it has reached the character), L7 (no `(kind)` tag), L8 (zones are named, never shown by id), L11 (region names), L12 (travel lists only known sites; `queue_move` refuses a dungeon nobody has told them of; settlements are not checked yet, that is S5).
- **S3.** In a fight a foe is `{key, name, side, fraction, condition}` (unhurt, hurt, bloodied, near death, down), with no hit points or potions; your own side keeps its numbers. The page shows the word and a bar for foes.
- **S4.** `here[].look` ("looks stronger than you", from the power ratio), and the inn's talk ends with the realm's state in words (`knowledge.realm`). Realm score stays out of every player answer.

Deviations from the proposal: (a) decision 10 asked for map grid labels like "C4"; the map draws no grid, so a label would point at nothing, and every zone already has a name (`locations.zone_names`), so zones are shown by name and compass word instead. (b) `mode` stays in the player state: the page's designer switch reads it. (c) Damage numbers in the fight's log lines are unchanged: they are what the character sees land. (d) Not yet done from section 5.1: faction and goddess numbers were never on the play page, and stay out of it; the news-from-elsewhere channel is S6.

Found on the way (not caused by G6): `tests/playtest/scripted_playtest.py dungeon demo 2000` had failed since G3 with "... is not here", because the script named the first companion in the region and G3 requires a companion to stand with the character. The script now sends for the first companion who can come and enters when they arrive; its digest was re-recorded once on purpose, `e4ab02a417e052b9` to `8bd3cffe4657aba4` (see PLAYABLE_PLAN.md). The 30-cycle playtest (`4e3a4128ab1b147e`) and the demo-seed age (`a67836ae03222574`) are unchanged.

---

## 8. Build notes (S5 and S6, 2026-12-05)

Tests: `tests/test_lore.py` (new), `tests/test_location_saves.py` (the format 2 to 3 migration). The module is `src/worldgod/lore.py`; it writes
only for a controlled person, into their own fields, so the three digests do not move.

- **Where the map starts.** A character's `home_region` is the country they begin in (set in `locations.arrive`). Its settlements are known from
  the start (`locations.known_sites`); every other settlement is known by standing in it, by being told, or by reading a map. The fog
  (`playermap.known_zones`) is `person.known_zones` (every zone they have stood on or been beside, written by `lore.visit` from `locations.set_zone`
  and `locations.put`), plus the zone of every site they know, plus where they stand. A character with no `known_zones` list (made before the list,
  never moved) still has their whole country. Standing on a zone also teaches the settlements and open dungeons that stand on that zone.
- **Bestiary.** After each dungeon fight `lore.learn_foe` writes the foe into each controlled member's `bestiary` (keyed by the foe's name):
  `fought`, `slain`, `look` (the foe's power over theirs, words from `knowledge.look`), and `notes` (a second fight teaches its speed, a third what it
  wears; words in `knowledge.foe_notes`). In a fight a foe in the bestiary carries `lore: {look, notes}` on its row in `combat.fighters`. Wild
  encounters outside dungeons are not written (not asked for, and they have no room to read).
- **Ask about the land.** `ask_about` (target `talker_here`: a person at the same place who works there or whom the character has met) names the nearest
  site of the teller's own country the asker does not know of (a settlement, or an open dungeon word of which has reached that country), with the
  compass word and the time away. It joins `known_sites` and the map. Once per teller per in-game day; a teller with nothing new is not offered. No
  random numbers: the nearest unknown place is told.
- **Readable things.** `buy_map` (market) and `buy_field_guide` (guild hall) put `traveller_map` or `field_guide` in the pack (one of each, priced in
  `knowledge.items`; the coin goes to the region's treasury as other counter purchases do). `read_lore` (target `readable_in_pack`) uses one up: a
  map shows the zones and settlements of the nearest neighbouring country with a settlement the reader does not know; a field guide opens a bestiary
  entry for every foe in the dungeons the reader knows of (`from_guide: true` until they fight it). All four are player-only: they are in the
  controlled-only extras of `agents.available_actions`, so the CPU's candidates and random draws are untouched.
- **Settlement gap closed.** `queue_move` refuses a settlement the character does not know of ("you do not know of that place"), as it already did for dungeons.
- **News (S6).** `lore.news` reads `world.events` at the moment of asking (no new world state): famine, a death that was not famine, a crime, brood
  crossings, wild creatures, the order/chaos balance and a new dungeon, each cut to one line with no numbers ("Famine has gripped Ashford.", "A wisp has
  been seen near Ashford."). Only events at least a day old and no more than four days old, not about the country the hearer stands in, and not heard
  before (`news_heard`). The inn adds up to two lines ("Word from elsewhere: ..."), the notice board one ("Word brought in: ..."). Knobs: `knowledge.news`.
- **Saves.** `FORMAT_VERSION` is 3. A format 2 character keeps their whole country on the map, gets an empty bestiary, no news heard and their
  current country as `home_region`.
- **Endpoint.** `GET /api/player/lore?player=p1` returns `{ok, bestiary: [{name, look, notes, fought, slain, from_guide}], pack: [{id, label, blurb, count, can_read, reason}]}`
  (a refusal is 200 with `ok: false`, like the other player endpoints).

Deviations: (a) "behind its own switch": there is no switch. The fog is a list a character carries, and the old whole-country picture survives for a
character without one, so a switch would have two meanings of "known" to keep; the content is the knob (`knowledge:` in config.yaml). (b) News is
not tied to "heard of" levels of places: the lines name a country, never a place the hearer has to know. (c) A teller's knowledge is their country's
settlements and the dungeons it has heard of, not a per-person memory: NPCs have no knowledge list to read.


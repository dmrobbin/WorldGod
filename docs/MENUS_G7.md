# G7: game menus (audit and plan)

Status: audit and plan by Thane, 2026-12-06. Nothing is built. G7 in GAME_PLAN: "Every menu in the W5 table is built, with its empty, error
and long states."

How this was found: the page read file by file (`src/worldgod/player/index.html`, `shell.js`, `screen_*.js`), the engine's player views read
(`playerview.py`, `session.py`, `lore.py`, `party.py`, `saves.py`, `gear.py`, `offers.py`, `retention.py`), the studio's routes listed from
`studio.py`, and the one save on disk measured (`saves/p1-character.save`). The page was read, not run: what a window does is taken from its
script, and has not been checked in a browser for this document.

## 1. What a menu must be (the definition of done)

A menu is done when, for every character the creation screen can make:

1. **It has a name and a place in the bar** (section 3), and a way back: the Back bar and Escape work as they do for the existing windows.
2. **Its data comes from one engine view.** The page binds to a shape written in `playerview.py` and derives nothing (the G6 rule). The view
   is player-only (it takes the player's id), shows only what the character knows, and does not change the world.
3. **It has all four states, drawn on purpose:**
   - *empty*: says what this is and what to do to fill it, with a step where there is one ("Nothing to read. A map from the market goes
     in your pack");
   - *error*: the engine's reason, in words, with the same retry the rest of the page uses (no raw ids, no "undefined");
   - *long*: a count, a search or filter once there are more than about 10 rows, a scroll area with the focus kept (`WG.keepFocus`), and a
     cap on what the engine sends (a `limit` and a `more` flag);
   - *partial*: a row whose data is only half known reads "not known yet", not blank.
4. **It works at 375 px and with the keyboard**, and the page does not freeze on a slow answer (a "Loading" row, the old rows kept).
5. **A test fixes the three shapes** (empty, one, many) for its view, so "done" is checked, not remembered (section 6, test 1).

## 2. Menu by menu

"Today" names the engine endpoint and the page window. "States" gives what is drawn now for empty, error and long, then what is missing.

### 2.1 Status

Today: `player_view.numbers` and `.equipment` (no endpoint of its own), window `win-sheet` ("Your character", `screen_sheet.js`), and the Main
screen's Status card (`screen_main.js`). Shows name, class, level, rank, power, coin (with the levy due), hit points, mana (with what the
passives hold back), experience to the next level, the six stats (base and effective), the worn pieces, the combat values and resistances.

States: empty: a character always exists when the menu does (the bar is hidden before creation). Error: none drawn (the state arrives with the
page). Long: not a list. A fallen character goes back to the create screen.

Missing: titles ("later" in the plan); the rank in words with what the next rank asks (`ranks.py` has the ladder; the sheet shows only the
letter); status effects (a character who is hurt, hungry or blessed: `person.cause_of_harm` and the blessing exist, nothing shows them);
equipment is a block at the bottom of this window, which Equipment (2.3) takes over.

Engine: no new endpoint. Add `numbers.rank_next` ({"rank", "needs": [words]}) and `numbers.conditions` ([{"label", "blurb"}]) to the existing
`numbers` block (view-only).

### 2.2 Inventory (the bar calls it "Pack")

Today: a "Pack" button in the bar that says "coming soon". Underneath: `numbers.pack` (the materials the market or the guild buys, with what
each fetches here, most valuable first), `numbers.consumables` (healing potions and camp kits, always listed, count 0 when none), and the Lore
window's "pack" (the readable things: a map, a field guide). The place screen's market and guild counters draw `numbers.pack` for a sale
(`screen_location.js: packItem`). These are three views of one pack and none of them is a window.

States: empty: none (no window). Long: the materials list is unbounded (every drop kind a character has met; today about 20 kinds at most, so
a filter is for the future more than now).

Missing: one window that shows everything carried in three groups (materials, consumables, readables) with counts and values, the total
worth, "where to sell" (the nearest buyer as a step), "use" for what can be used outside a fight (drink a potion: the menu already has
`drink_potion`), and a sort and filter. Weight and slots do not exist in the engine: `person.inventory` is a dict of counts.
Drop does not exist and nothing reads it. Gear is not in the inventory at all (2.3).

Engine: new `GET /api/player/pack?group=&q=&sort=` -> `{"groups": [{"id": "materials" | "consumables" | "readables", "label", "rows": [{"id",
"label", "count", "unit", "value", "blurb", "can_use": bool, "use": {"action", "target"}?, "sell": step?}], "total_value"?}], "count":
int, "more": bool}`. It reads `playerview.pack`, `consumables` and `lore.pack_view`, and gets the "sell" step from `refusals.step_to`
(the nearest market or hall, built for the sign-on flow). View-only. The sale and the use stay menu entries (`sell_at_market`,
`drink_potion`), so a button on a pack row calls the same interact route as the place screen.

### 2.3 Equipment

Today: `player_view.equipment` (worn pieces: slot, name, material, grade, enhancement, enchantment, bonus, proficiency, condition) drawn as
a list in the Status window. There is no player action to wear, stow or swap a piece: `equip` in `actions.yaml` is the CPU's "take up gear".
The engine has the pieces: `gear.worn_items`, `gear.stowed_items` (owned, not worn: a class change stows everything worn, `gear.py:361`),
the 14 slots in `config gear.slots` and the slots a class must fill (`gear.wear_slots`).

States: empty: "Nothing equipped." with no next step. Long: 14 slots at most worn, plus however many stowed (unbounded after many class changes
and finds).

Missing: the slot grid with empty slots shown (and which a class wants: `wear_slots`), the stowed list, compare before equipping (the
attack or armour change, proficiency, the enchantment), and the equip and stow actions. Pieces at the smith (`custody`, `ready`) show only as a
`condition` tag.

Engine:
- new `GET /api/player/equipment` -> `{"slots": [{"slot", "label", "wanted": bool, "worn": piece | None, "options": [piece id]}], "stowed":
  [piece + "compare": {"slot", "attack": +x, "armour": +x, "stat"?: +x, "verdict": "better" | "worse" | "same"}], "away": [piece with "where"]}`
  (view-only; `compare` is the same sums `playerview.equipment` uses, so it cannot disagree with the sheet).
- two new instant actions, `equip_piece` (target: a stowed piece id, or a piece lying in the region that the slot could take) and
  `stow_piece` (target: a worn piece id), each with its effect code (`gear.equip` is the CPU's version: it takes whatever suits for every
  empty slot, from the region's unclaimed pieces and the character's own stash (`gear._takeable`); the player's version takes one chosen
  piece) and refusals (in a fight, on a trip, asleep, a class that cannot wear it:
  `proficiency` 0). They move the character's own numbers, so they are logged as instants and replay like any other. They are the only
  non-view change in this document besides 2.5 and 2.15.

### 2.4 Skills

Today: `GET /api/player/tree` (the family's spine, the class branch, progress), `GET /api/skills/browse` (the skill book), windows `win-tree`
and `win-book` (`screen_skills.js`). The Class screen (`screen_class.js`) handles a class change with its preview card.

States: empty: a new character with no skill learned shows the spine with locked rows ("a group opens once its first skill is learned" hint).
Error: the page shows the engine's reason. Long: levels are grouped in tens, which is the long-list answer already.

Missing: nothing structural. Two small things: the skill window's hint says "for now" (a placeholder), and the book and the tree are two
windows where the book is a drill-down of the same thing (merge as a tab, section 3). No engine change.

### 2.5 Journal

Today: none. The goal line (`shell.js renderHeader`) is worked out on the page from the state ("Choose what to do next" is the fallback), and
what is known to a character is scattered: `person.known_sites` and the dungeons heard (`dungeon_options`), `person.news_heard` (the news from
elsewhere), the dungeon held for the newcomer (`reservations`), commissions with a smith (`gear.custody`, `ready`), offers waiting
(`offers.view`). GAME_PLAN W7 says the goal line is "drawn from the journal", so the journal comes first.

States: empty: a new character still has a goal ("Sign on at the guild hall in Capital"), so a journal is never blank; below it "Nothing
else yet" with how to fill it. Long: news and rumours grow without end (cap at the last 30, newest first).

Missing: everything.

Engine: new `GET /api/player/journal` -> `{"goal": {"id", "text", "step": step | None}, "goals": [same, ordered], "heard": [{"kind":
"dungeon" | "news" | "place", "text", "step"?, "beat", "clock"}], "orders": [{"piece", "where", "state": "with the smith" | "ready to collect",
"ready_in"?, "step"}], "held": {...}?, "offers": [...]}`. A new module `journal.py` owns `goals(world, content, person)`: an ordered list of
the next sensible steps, from rules over state the engine already has (not signed on and no dungeon: sign on; short of a party; a piece
ready to collect; hurt: mend; a prompt waiting; nothing else: "The guild board might have work"). `player_view` gains `goal` (the first
of them), and the page's goal line reads it, so the heuristics in `shell.js` go away and G8 builds on the same function. View-only.

### 2.6 Map

Today: `GET /api/player/map?to=&scale=` (`playermap.view`: the fogged SVG, the places the character can go with times, the route), window
`win-map` (`screen_map.js`): the SVG with hit targets, a list beside it (the keyboard way in), a route card with Go and Cancel.

States: empty: "No places are known yet." (the list). Error: a route that cannot be made says why. Long: the list is every known place; no filter yet.

Missing: "where you've been" and "what you've heard of" as separate marks (the list says only "Route"/"here"/"Not reachable"); a filter on the
list; legend. Engine: add `places[i].status` ("visited" | "heard of" | "here") from `known_sites` against what was stood in (`lore.visit`
records stood-in sites; heard-of ones come from rumours and news). View-only.

### 2.7 People

Today: window `win-people` (`screen_people.js`). It is not "people you've met": it is the studio's account tab: "Your character", log off,
log on, give up (with confirm in place), and "Take up someone" (the `claimable` list, with a filter at 10 or more). People met exist in the
engine as `person.met` (ids) and the roster at the guild hall (`knowledge.known_people`), and the Dungeons window's companion rows show
the ones that can join.

States: empty: "Nobody is free to take up." Long: filter at 10.

Missing: the list of people the character has met, with what they are (class, role, how strong they look: the words `knowledge.look` uses),
where they were last seen, and what they offer (a smith, a trainer). The engine does not remember where someone was last seen.

Engine: new field `person.seen` ({id: {"site", "place", "beat"}}, controlled people only, written where `met` is written, save migration 4)
and new `GET /api/player/people?q=&where=` -> `{"people": [{"id", "name", "cls", "role", "look", "last_seen": {"where", "clock"}, "here":
bool, "party": bool, "services": [...]}], "count", "more"}`. Group by settlement. Nobody's current place is shown unless they stand with the
character (no leak); "last seen" is the memory, which can be wrong, and the row says "last seen".

### 2.8 Party

Today: `POST /api/player/party` (set the party; it has no read), `GET /api/player/dungeons` (companions, followers, party size), and the Dungeons window's
"Go in" tab (`screen_dungeons.js`): the companion rows (here, coming, "can be sent for"), take along and part ways, the party size with its
next step. `party.view` gives {id, name, cls, here, coming, arrives_in, label}. After the sign-on work, the hall's step is "Take X along".

States: empty: "Alone" with the next step to find companions (done in the dungeons view). Long: at most 6 (max party), the roster at a hall is
long (filter missing).

Missing: a window of its own (it is a tab inside Dungeons today, so a character in the middle of nowhere never sees their party), each
companion's state in words (unhurt, wounded, out of mana, hungry), their rank, whether they follow, and part ways in the same row.
Formation does not exist (combat has no positions).

Engine: extend `party.view` rows with `condition` ("unhurt" | "wounded" | "badly hurt"), `rank`, `follows` (view-only), and a new
`GET /api/player/party` (the path has only the POST today) answering the full view: members, size rule, roster when at a hall, next step.

### 2.9 Trade

Today: no window, and the plan's principle 3 says "services belong to people in places": the market board (`sell_at_market`, prices in coin,
what each sale fetches, the treasury's limit in words), the guild counter, the infirmary's potions, the guild's camp kits and the lore and
map sellers all live on the place screen, with price and refusal (G4 done).

States: empty: a counter with nothing to sell says so. Long: the pack's rows (2.2).

Missing: nothing that belongs in a window. What the W5 row asks for ("buy and sell with a merchant, prices in words and coin") is the place
screen's job; the gap is only finding it: the Pack window's "sell where" step (2.2) and the journal's goal. Recommendation: **no Trade window**
(question 4).

### 2.10 Crafting and commissions

Today: the smithy and enchanter services on the place screen (G3, G4); `collect_gear` first in the Main card's actions when a piece is ready;
a piece's `condition` ("with the smith", "ready to collect") in the equipment list; `costs.ready_in` for the wait. A character who has left
the smithy sees nothing of an order unless the piece shows in Status.

States: empty: nothing. Long: a player has a few orders at most.

Missing: "orders placed, waiting and ready" as a list.

Engine: no new endpoint: `journal.orders` (2.5) and `pack.away` (2.3) are the same rows; the window is a tab of the Journal. Each row has
the step that goes there or collects the piece.

### 2.11 Rest and camp

Today: sleeping is in the "Travel and sleep" window (`win-travel`, `screen_travel.js`) from `location.actions.sleep` (inn and home: fee,
wakes, why not, next step) and `wait.until`; the guild's rest is the `rest_at_guild` row (a small fee), the infirmary's treatment is
`treat_wounds`, a camp kit is used in a dungeon's safe room (`expedition.py`). "Camp in the field" does not exist.

States: empty: not a list. Error: a refusal gives missing and next step (done).

Missing: one place that answers "where can I rest, what does it cost, what do I get back": hit points and mana now and after, time, fee, the
options in this settlement, and the camp kit count with what it does. A wounded character today has to know there are three different
buttons in three places.

Engine: new `GET /api/player/rest` -> `{"now": {"hp", "hp_max", "mp", "mp_max", "label"}, "options": [{"kind": "inn" | "home" | "guild" |
"infirmary" | "camp_kit", "label", "fee", "time", "restores": words, "eligible", "missing", "next_step", "action"?}]}`. It is built from
`sleeping.can_sleep`, `counter.guild_rest_refusal`, the infirmary's `treat_wounds` row and `consumables`, reusing their refusals, so the
reasons are the ones the place screen gives. View-only. Rest in the field is a design question (question 7).

### 2.12 Log

Today: the log box on every screen (`renderLast`): the last beat's, or the last timed run's, events for the character, as story lines.
`_last_cycle_for` returns the last record only. The engine keeps events for a window (`retention.py`: 240 beats in full, up to 5000 major
ones before that), so older minor events are gone.

States: empty: "Nothing has happened yet" (drawn). Long: not available, only one run is shown.

Missing: a history. A player who walked for two days cannot read what happened on the first.

Engine: new field `person.story` (controlled people only: a capped list of {beat, clock, kind, text}, 400 lines, save migration 4)
appended by the session where it already builds the character's rows (`skip`, `interact`, `answer_offer`, `advance`), so the log is the
same text the page was given, not a second telling. New `GET /api/player/log?before=&kind=&q=&limit=` -> `{"days": [{"label": "Day 3",
"lines": [...]}], "more": bool}`; `kind` filters on the groups the page already styles (fights, money, travel, people, system). The simulation
never reads it; no-player worlds never write it. View-only reading of stored text.

### 2.13 Help and glossary

Today: nothing. `actions.yaml` has no `description:` on any of its 231 top-level entries; the verb and the refusal text are the only explanation; the
terms the page uses (beat, rank, power, ward, armour, grade, levy, essence) are explained nowhere. GAME_PLAN G8 needs "every command has its
description", so this slice is shared with it.

States: empty: not a list. Long: a glossary of about 60 terms and the commands, searchable.

Engine: new `content/help.yaml` (terms: id, label, text; keys; "how to" topics) and a `help:` line on each action a player can see (a test
lists the ones without), and new `GET /api/player/help?q=&term=` -> `{"terms": [...], "commands": [{"verb", "group", "where", "time", "help"}],
"keys": [...]}`. `term=` answers one entry so the page can link a word in place (a tooltip or a "what is this" link on the sheet). Static
content, no state.

### 2.14 Settings

Today: nothing. The page is dark only (`color-scheme: dark`), has a reduced-motion rule, and no stored preference
(no `localStorage`); studio switches (world mode, god view) exist for designers.

Missing: text size, theme, reduced motion override, key hints, the pace of timed runs, and for a character: log off, give up, take up
someone (today's People window, 2.7).

Engine: none. Preferences are the browser's (a single player, one machine); the character actions that live in People move to a "Character"
tab here. If settings must follow the player between machines that is a save-file question (question 10).

### 2.15 Save and load

Today: engine only. `saves.save(world, name)` and `saves.load(name)` (format 4, migrations, build fingerprint), `saves.list_saves()`, and
one use: `log_off_character` saves `<player>-character`. No studio route. **The save is the whole world**, not the character: the one on disk
is 213 MB (an aged demo world with its histories), so a "slot" is a heavy object, a save and a load will take seconds and a few slots
fill a disk.

States: empty: "No saves yet". Error: unreadable, newer format (`load` raises with the formats), another build (`same_build` false),
a name that is not allowed. Long: a handful of slots.

Missing: everything between the engine and the player.

Engine: new routes on the session (studio-level, as `start` is): `GET /api/player/saves` -> `{"slots": [{"slot", "label", "when", "character":
{"name", "cls", "level"}, "where", "clock", "bytes", "format", "same_build": bool, "ok": bool, "problem"?}], "auto": [...]}` read from a small
sidecar `<name>.json` written beside each save (a read of the pickle itself is the whole world); `POST /api/player/save {slot}` and
`POST /api/player/load {slot}`. A load replaces the session's world (`session.start` closes the seats since the hang fix; the same path
applies) and returns to Main; a load of a different build says so first. Slot names are fixed ("auto-1", "auto-2", "slot-1" to "slot-3") so
the name rules never reach the player. Compress the pickle (zlib) before offering slots: measure first (question 9).

### 2.16 Windows that are not in the W5 table

- **Main** (`view-home`): the default view. Keep. Its "Other windows" list becomes the More sheet's content (section 3).
- **Actions** (`win-menu`) and **The place** (`win-place`): the whole menu and the place's own. Keep; they are the services' home and not
  menus in this sense. "Actions" should lose its bar-level status once the Main card carries the verbs (it is reached from "All actions").
- **Travel and sleep** (`win-travel`): sleep and wait move into Rest (2.11) and the Map's route card; the walk list is already on Main.
- **Dungeons** (`win-dungeons`): the party half moves to Party (2.8); the "Last run" tab and "Go in" stay and move under Journal as
  "Dungeons" (heard of, with steps) so the bar has one slot, not two.
- **Lore** (`win-lore`): the foes and the readables join the Journal as "Foes" and "Reading" (the readables are also in Pack).

## 3. The menu bar (recommendation)

Today the bar is: Main, Status, Pack (soon), Skills, Lore, Map. Fifteen menus will not fit, and a phone shows five or six. Proposal:

| Slot | Contains | Replaces |
|---|---|---|
| **Main** | the default screen, with what you can do here | (unchanged) |
| **Status** | tabs: Status, Equipment, Skills (the tree and the book as a sub-tab) | Status, Skills, Skill book |
| **Pack** | tabs: Carried, Orders | Pack (soon), the Orders half of Crafting |
| **Journal** | tabs: Now (goals), Heard, Foes and Reading (today's Lore), Dungeons, Log | Lore, the Dungeons window, the log's full view |
| **Map** | unchanged | |
| **Party** | tabs: Party, People met | the party half of Dungeons, the People window's first half |
| **More** | a sheet: Rest, Help, Settings (with the Character tab: log off, give up, take up), Save and load | Travel and sleep, People's second half |

That is seven bar slots (Main, Status, Pack, Journal, Map, Party, More) from six today, and every W5 row has a home. On a phone the bar
shows Main, Status, Pack, Map and More, and Journal and Party move into the More sheet (the same sheet, bigger). Merges and why: Skills
into Status because both answer "what can my character do", and a tree is a tab, not a place; Lore into Journal because both are things the
character has learned or been told; Party with People because both are "who"; Rest into More because it is a once-an-hour decision that the
Main card already surfaces when it is the next step (the goal line says "Rest at the inn"), not a daily destination. A badge on a slot says
something is waiting (an order ready to collect on Pack; a sign-on or class offer on Main).

Note: a window may open another window (the Pack row's "sell where" opens the Map's route), but a slot is a place to go, never a step
deeper (the existing rule in `shell.js`).

## 4. The slices, in build order

Same rules as G4: each slice ends with the three digests unmoved (30-cycle `e49d315290805e39`, dungeon `f02fb81ca861afc3`, the age check),
the PyPy determinism test, its new tests, the full suite, and a browser check at 375 and 1280 px with the keyboard. The new views are
player-only and read-only; the only state added is `person.story` and `person.seen` (controlled people only, never read by the simulation,
never written in a world without a player, so the digests cannot move) and the equip and stow actions (a player's own gear, logged as instants).

| # | Slice | Engine | Page need (for Lumi) | Mockup? |
|---|---|---|---|---|
| M0 | **The bar and the More sheet** | none | Seven slots; a More sheet; tab component inside a window (the Status and Journal tabs reuse `WG.tabs`); a badge on a slot; phone bar of five. The windows already exist, so this only regroups them. | **Yes: the bar and the sheet** |
| M1 | **Journal and the goal line** | `journal.py`, `/api/player/journal`, `player_view.goal`; `numbers.rank_next` and `conditions` | The goal line reads `state.goal` and its step is clickable; Journal window: Now, Heard (with steps), Dungeons; empty state with a suggestion; Status gets the rank line and conditions | No (rows and tabs already exist) |
| M2 | **Log and the story store** | `person.story`, save migration 4, `/api/player/log` | A Log tab with day headings, kind chips, search, "Load earlier" (a long-list pattern shared with M5 and M7) | No |
| M3 | **Pack and orders** | `/api/player/pack`; orders rows in `journal` | Pack window (Carried: three groups, sort, filter, a Sell step per row, a Use button; Orders: state tags and the step); the bar's "Soon" goes | No (list rows and chips) |
| M4 | **Equipment** | `/api/player/equipment`; `equip_piece` and `stow_piece` with refusals; the Status block becomes a tab | A slot grid (14 slots, empty ones shown), a stowed list, a compare card before equipping | **Yes: the slot grid and compare card** |
| M5 | **Party and People** | `person.seen` (migration 4, with M2), `/api/player/people`, `party.view` condition and rank | Party window: members with state words, the roster when at a hall, take along and part ways; People met tab with search, grouped by settlement; the Take up someone, log off and give up part moves to Settings in M8 | No |
| M6 | **Rest** | `/api/player/rest` | A Rest sheet in More: now (bars), options with fee and time, the refusal and next step as on the place screen | No |
| M7 | **Help and glossary** | `content/help.yaml`, `help:` on every player action (a test), `/api/player/help` | A Help window: search, terms, commands by group, keys; a "what is this" link on terms in the sheet and the goal line | No |
| M8 | **Settings** | none | Text size, theme (dark and light), reduced motion, key hints, the Character tab (the old People actions, with confirm in place) | No (a form) |
| M9 | **Save and load** | sidecar meta, `/api/player/saves`, `save`, `load`; compress the pickle if the measure says so | A Save and load window: slots as cards (name, level, place, clock, size), save and load with a confirm in place, the problem text for an unreadable or other-build save; an autosave line | **Maybe:** only if Daryl wants cards rather than rows (question 9) |

Why this order: M0 first because every later window needs a place in the bar; M1 because the goal line is on every screen and G8 needs it;
M2 early because a log cannot be backfilled (the sooner it records, the more history a tester has); M3 and M4 are what a character feels
missing most (the pack and the gear); M5 to M7 are lookups; M8 is the cheapest; M9 last because the size problem needs a decision first and
a mistake there loses a player's save.

Dependencies: M1 before M3 (orders come from the journal), M2 and M5 share the migration (one format bump, 4 to 5), M7 shares its `help:`
lines with G8's "every command described".

## 5. Tests that make "done" checkable

1. **The state matrix**, `tests/test_menu_states.py`: for each new view, a fresh character (the empty shape: every key present, `rows == []`,
   a non-empty `empty` hint), one with a few rows, and one with 300 (capped, `more` true, answered in under a second); no character
   gives the same refusal as the other routes (400 with the reason).
2. **No leaks:** the people and map views never name a place a character has not been told of.
3. **View-only:** each view is called twice and the world's digest (`input_log` and the signature of a beat) is the same before and after.
4. **Actions with their effect:** `equip_piece` and `stow_piece` refuse in a fight, on a trip, asleep and for a forbidden class; a replay
   from the instant log reproduces the gear.
5. **Help covers the game:** every action a player can see has a `help:` line, and every term the page uses is in `help.yaml`.
6. **Saves:** a save written with the sidecar lists, loads back to the same world, and a corrupt or newer-format file lists with a problem
   and does not raise.

## 6. What I have not verified

- The page: nothing here was run in a browser; the descriptions of the windows are from reading their scripts.
- The size of a save for a character who has just started (the 213 MB figure is one aged world's), and how long a load takes.
- That the story store and `seen` stay out of the digests: it follows from the digests hashing events, power, faction, region, xp, treasuries
  and the pressure score, and from the inputs, not the person's fields, but each slice must show it by running them.
- The Journal's goal rules are my reading of what a newcomer needs; they have not been played.

## 7. Questions for Daryl

1. **Weight or slots in the pack?** The engine has none. *Recommend: no.* A count of kinds and the value, until loot is heavy enough to
   matter; a weight limit is a combat-style rule that changes every dungeon run.
2. **Can the player drop or throw away items?** *Recommend: no drop for now:* sell, stow or keep. Junk rows are few and the sale already
   gets rid of them; a drop with confirm in place can follow if the pack gets noisy.
3. **Where can the player change gear?** *Recommend: anywhere they are not in a fight, on a trip or asleep, instantly.* Limiting it to
   an inn or home adds a trip with nothing to decide.
4. **A Trade window, or only the place?** *Recommend: only the place* (principle 3), with the Pack's "sell where" step and the goal line
   finding the market. A window of prices away from the person who pays them undoes G3.
5. **What goes in the Journal besides the goal, rumours and orders?** *Recommend: nothing yet.* Contracts and quests wait for the guild's
   board to have jobs; an empty "Quests" tab is worse than none.
6. **How much log is kept?** *Recommend: 400 lines (a few days of play), with a "Load earlier" that says when it runs out.* Bigger costs
   save size for no reader.
7. **Can the player camp in the field?** The plan's "Rest and camp" says camp in the field. Today a camp kit works only in a dungeon's
   safe room. *Recommend: not in G7;* resting is the inn, home, the guild and the dungeon camp, and a field camp (a kit used on the road,
   with a chance of a wild meeting) is its own small design after the wild-fights work, since the road now bites.
8. **Is there a formation in the party?** *Recommend: no.* Combat has no positions; the turn strip already shows the order. Show the
   party list, not a grid.
9. **Save slots: how many, and may a load rewind the whole world?** A save is the whole world and one aged world is 213 MB.
   *Recommend:* two rotating autosaves (before a dungeon entry, and at bedtime) plus three manual slots, compressed once measured; a
   load replaces the world and says so first; in a session with two seats, only the host may load. A character-only save (the person
   and what they carry, put into a fresh world) is a different and much harder feature and I would not start it.
10. **Settings: what must stay with the player?** *Recommend: text size, theme (add a light theme), reduced motion and key hints, kept in
    the browser.* Preferences that change what the world does (stop a run when a stranger appears) are a separate decision and I would
    leave the stops as they are.
11. **Who writes the glossary?** About 60 terms and a line for each player action. *Recommend: I draft them from the content's own words
    in the System voice (short, plain, no numbers the character does not know), and you read the first twenty before the rest.*
12. **Do I move log off, give up and take up someone out of People into Settings?** *Recommend: yes,* under a "Character" tab with confirm
    in place as now. People should mean the people the character has met. (Take up someone is a studio tool for testers; it can sit behind
    the god switch.)

## Decisions (Daryl, 2026-12-06)

Yes to all twelve recommendations as written: no pack weight, no dropping, gear swaps anywhere safe and instant, no Trade window,
no quests yet, a 400-line log, no field camp in G7, no formation, 2 autosaves plus 3 manual compressed save slots (load rewinds
the world; host-only with two seats), client-side settings plus a light theme, Thane drafts the glossary and Daryl reads the first
20 terms, and the account actions move to Settings. Mockups first for the menu bar with its More sheet (M0) and the Equipment
slot grid with compare (M4).

Mockups approved by Daryl (2026-12-06): menu bar M0 https://claude.ai/artifact/252KyA4XXGGxb9YGwmqpFf and Equipment M4
https://claude.ai/artifact/1TgKNb2jPDcopSssw3i5gv. All 14 slots shown; badges in the accent blue; the bar gets a seventh column.

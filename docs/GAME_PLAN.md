# From simulation to game: plan

Status: proposal for Daryl's review, 2026-12-02. Nothing here is built. It follows `docs/PLAYABLE_PLAN.md`, which made
the world controllable. This plan makes it a game. The "System" ideas (deeds, titles, hidden classes, quests from world
pressure) come after it and build on it.

## Where we are

- **Location is a region.** A person has `region` and nothing finer. A settlement is a marked zone with a capacity and
  a purse. It has no buildings. Services find their provider with target kinds such as `smith_in_region` and
  `trainer_in_region`, so a smith anywhere in the region can serve you without either of you moving.
- **The map** is `report.map_svg`: a 20×14 grid of squares coloured by terrain, region borders, a C or v for each
  settlement and a diamond for each dungeon. The report, the studio and the play page all use it.
- **The play page** is a set of windows (`player_page.html`, about 700 lines): session, create, character, actions,
  prompt, dungeons, people, skill book, skills, combat. It shows the world as the simulation sees it: every action
  the rules allow, people anywhere, the beat counter.
- **Time** is shown as beats and cycles, and the player advances with "Next beat" or a cadence. The player has to
  understand the clocks to play.

The engine underneath is strong: deterministic, conserved coin, turn combat, classes, dungeons, an input log keyed by
player id, saves. This plan keeps all of it.

## The goal

Two ways into one world:

- **World mode** (the studio): generate a world, run it, tune it, read reports. Every number is visible. This is
  today's studio, unchanged.
- **Adventure mode** (the play page): you are one person in that world. You see what they see and know what they
  know. You walk to the smithy, talk to the smith and commission a sword. Time passes because you did something, not
  because you pressed "Next beat".

The test for every screen in adventure mode: **could a new player who has never seen the studio use it without help?**

## Principles

1. **The simulation stays the truth.** Adventure mode is a lens on the same world, not a second game. Every player
   action still becomes an intent in the input log, and the determinism and ledger checks still hold.
2. **Everything is somewhere.** Every person, service and thing has a location. To use it, you go there.
3. **Services belong to people in places.** A commission is a conversation with a smith in a smithy, not a menu row.
   One pattern (go, find, talk, choose) serves every service.
4. **Show the character's knowledge, not the simulation's.** People you haven't met, places you haven't heard of and
   raw numbers (power, realm score, drives) are hidden, or put into words.
5. **Time is spent, not stepped.** Actions take in-game time ("Travel to Lowmere, about 3 hours"). The clocks run
   underneath. The player never needs the words "beat" or "cycle".
6. **Nothing unexplained.** Every command says what it does, what it costs and what it needs. Every screen with
   nothing on it says why, and what to do.
7. **One look.** One design system for every screen: the same window, button, list row, tooltip and focus style.

## Workstreams

| ID | Workstream | Kind of work |
|---|---|---|
| W1 | Location and movement | Engine |
| W2 | Places and services | Engine and content |
| W3 | Knowledge and the player's view | Engine and front end |
| W4 | Design system and screen shell | Front end and design |
| W5 | Game menus | Front end |
| W6 | Maps | Front end (rendering) |
| W7 | Guidance and onboarding | Design, writing and front end |
| W8 | Time, as the player feels it | Engine and front end |

### W1: Location and movement

A location ladder, from coarse to fine:

| Level | What it is | Exists? |
|---|---|---|
| Region | A faction's land | Yes |
| Zone | One map tile, with terrain | Yes |
| Site | Something on a zone you can enter: a settlement, a dungeon entrance, a landmark, a camp | Settlements and dungeons, as zone marks |
| Place | A spot inside a site: the smithy, the inn, the guild hall, the temple, the market, a home, a dungeon room | No |

- Every person gets a position: a zone, plus a site and a place when they're inside one. `region` is kept, derived
  from the zone, so every system that reads it keeps working.
- **Where NPCs are.** NPCs need believable positions, but not a full daily routine. A first rule: a person with a
  workplace (smith, innkeeper, trainer, priest, guard) is at it during working hours, and at home or the inn at night.
  Everyone else is in their settlement's square, or out on whatever their action is (hunting in a zone, travelling,
  in a dungeon). Positions are set on the action clock, from the action each person chose.
- **Travel.** Zones join their neighbours. Moving costs in-game time by terrain (a road, later, costs less). Moving
  inside a settlement is quick. Travel can be interrupted: an encounter with wild creatures or raiders uses the
  existing combat.
- **Interacting with people.** The target kinds that now mean "in the region" come to mean "at the same place" for a
  player's character. For CPUs the same rule holds once their positions are believable. Until then it can be tuned
  per kind, so the simulation's balance isn't disturbed all at once.
- Saves get the new fields with a version number. The digests move, and are re-recorded on purpose.

### W2: Places and services

- **Places as content** (`places.yaml`): each kind of place (smithy, inn, guild hall, temple, market, trainer's hall,
  home, gate) names what it's for, who works there (by class or role) and which services it offers.
- **Settlements get places** when the world is built, by size: a village has an inn, a market stall and maybe a smithy.
  A city has all of them, some more than once. Names are generated ("The Bent Nail", "Hollow Oak Inn").
- **Services as data.** A service is a conversation: whom you speak to, what they offer, the prices, and which existing
  action it runs (commission, enhance, enchant, train, buy, sell, rest, recruit, pray, take a contract). The engine
  already has every one of these as an action. This maps them to people in places.
- **The reference workflow**, built first and end to end: go into town, go to the smithy, talk to the smith, commission
  a piece, choose the material and grade, see the price and the wait, pay, come back later, collect. Every other service
  copies it.

### W3: Knowledge and the player's view

- **What the character knows**: places visited and places heard of (from rumours, the guild board, people), people met
  (by name, with what they do), dungeons known, prices seen.
- **Your own numbers are always shown** (Daryl's decision): every stat, derived value and skill value of the player's
  own character.
- **Hide the machinery about everything else.** Realm score becomes words ("The roads are dangerous; the Crown's patrols are thin"). Power
  becomes a feel for how strong someone looks next to you ("They look far stronger than you"). Drives and decision
  scores are never shown.
- **The studio keeps the god's view.** A debug switch can show it in the play page during development. Players never
  see it.

### W4: Design system and screen shell

- **Visual direction first**, as mockups for Daryl to approve before anything is built. Decided: clean and futuristic
  "system window" panels (see the decisions). The mockups show a few takes on it.
- **Design tokens**: colour (light and dark), type scale, spacing, borders and window frames, focus rings, and motion.
  One stylesheet that every screen uses.
- **Components**: window, list row, button (main, secondary, danger), tab, tooltip, meter (hit points, mana,
  experience), toast and notification, confirm-in-place, empty state, and keyboard hints.
- **The shell**: a location header ("Ashford · The Bent Nail · evening"), the main view, a side panel (party, vital
  meters), the log, and a menu bar. The D1 turn strip stays for combat.
- **The page is too large for one file.** It splits into modules (still no build step): one script per screen, one shared
  stylesheet.

### W5: Game menus

The menus a player of this genre expects, each with its empty and error states:

| Menu | Holds | Exists today |
|---|---|---|
| Status | Name, class, level, experience to the next level, stats, rank, titles (later) | Partly ("Your character") |
| Inventory | Items, with weight or slots, sort and filter, use, drop | No |
| Equipment | The 11 slots, compare before equipping, what's stowed | No |
| Skills | The family tree, choice groups, the skill book | Yes, bare |
| Journal | Current goals, rumours, contracts (quests later) | No |
| Map | Where you are, where you've been, what you've heard of | No (the god's-view map only) |
| People | People you've met, where you last saw them | Partly (it lists everyone) |
| Party | Companions, their state, formation | Partly (in dungeons) |
| Trade | Buy and sell with a merchant, prices in words and coin | No |
| Crafting and commissions | Orders placed, waiting and ready | No |
| Rest and camp | Rest at an inn, camp in the field | No (automatic) |
| Log | What happened, filtered to your character, worded as story | Partly (last beat only) |
| Help and glossary | Every term and command, explained | No |
| Settings | Text size, theme, speed, keys | No |
| Save and load | Slots, with a description of each | Engine only |

### W6: Maps

The topo-scan page lists no licence, so we can't use its output. We take the look (contour lines, a few palettes,
labelled markers) and draw our own map from our own data. It's deterministic from the seed, like everything else.

- **Height field.** Each zone gets a height from its terrain (mountain high, marsh low), smoothed and given detail
  with seeded noise, at several samples per zone.
- **Contours.** Marching squares over the height field gives contour lines, drawn as SVG paths. Water and forests are
  shaded areas. Roads and rivers come later.
- **Three scales.** The world (regions and sites), the region (zones, sites, the route you travel) and the settlement
  (a schematic of its places, as a set of labelled buildings, not a walkable grid).
- **Palettes.** Two or three, chosen to fit the visual direction (for example parchment, night and "System scan").
- **Fog.** The player's map shows only what the character knows (W3). Unvisited places are sketched faintly or hidden.
- **Use.** Click or press Enter on a place to travel there, with the time it will take.
- **Accessible.** Every marker has a text label and a list alternative. The map is never the only way to travel.

### W7: Guidance and onboarding

- **A first hour that teaches by doing.** A new character arrives in a town with a short, written goal: register at the
  guild, buy something to drink or eat, equip your kit, take your first contract. Each step uses a real system.
- **"What now?"** A goal line is always visible: the next thing worth doing, drawn from the journal. It's never empty:
  if nothing is open, it suggests something ("The guild board might have work").
- **Every command explained.** A one-line description on each, what it costs (time, coin, mana) and why it is greyed
  out when it is.
- **Notifications in the System voice** for level-ups, new skills and discoveries: short, ranked, and gathered in the
  log.

### W8: Time, as the player feels it

- **The clock reads as a time of day and a date**, with day and night. Beats and cycles disappear from the play page.
- **Actions have durations**: travel by distance and terrain; a commission takes days; a rest lasts until morning. While
  an action runs, the world fast-forwards at a readable pace and stops if something needs the player (an encounter, a
  prompt, a message).
- **When the player is idle,** the world waits (already decided: the world pauses in menus). There's no "Next beat"
  button in adventure mode. "Wait" and "Rest until…" replace it.
- **The studio keeps** beats, cycles and the cadence controls for designers.

## Milestones

Each milestone ends with the full PyPy suite passing, the digests re-recorded on purpose where they moved, a browser
check of every changed screen (desktop and 375 px, keyboard), and a status entry here.

| # | Milestone | Done when | Depends on |
|---|---|---|---|
| G0 | **Checkpoint** | The playable work is committed, Daryl has done the hands-on test in `TESTING_GUIDE.md`, and his findings are a list in this document. | nothing |
| G1 | **Look and shell** | Daryl has approved a visual direction from mockups; the tokens, the components and the shell are built; the existing windows are moved into the shell without losing anything. | G0 |
| G2 | **Location model** | Every person has a zone and, inside a site, a place; settlements have places; CPU people stand where their action puts them; travel between zones costs time; saves carry the fields; the ledgers and determinism hold. | G0 |
| G3 | **The vertical slice** | A new player can, with no help: arrive in town, find the smithy, commission a sword, travel to a dungeon by the map, fight, come back, collect the sword. Only the player's character uses the new "at the same place" rule. | G1, G2 |
| G4 | **Every service** | Trainers, inn, guild, temple, market, enchanter, healer and recruiting all follow the slice's pattern; the old action menu is gone from adventure mode. | G3 |
| G5 | **Maps** | The topographic renderer draws the world, region and settlement maps; travel works from the map; fog follows knowledge. | G2 (the renderer itself can start at G0) |
| G6 | **Knowledge and hiding the simulation** | The play page shows only what the character knows; numbers the player shouldn't see are words or hidden; the god's view is a debug switch. | G2 |
| G7 | **Game menus** | Every menu in the W5 table is built, with its empty, error and long states. | G1 (each menu also needs its engine piece) |
| G8 | **Guidance** | The first hour is written and playable; the goal line is always shown; every command has its description; a new player tester can play 30 minutes without asking a question. | G3, G7 |
| G9 | **Time feel** | The play page shows only the in-game clock; actions have durations; "Wait" and "Rest until" replace "Next beat"; fast-forward stops for anything that needs the player. | G2, G3 |
| G10 | **CPUs in the world** | The "at the same place" rule applies to everyone; the balance harness at 100 cycles shows no regression in population, famine, treasuries or deaths. | G4, G9 |
| G11 | **Equipment** | Real item types replace the generic gear categories, per docs/EQUIPMENT_PROPOSAL.md: every class can fill every slot (Clothing for everyone), armour weights (Clothing, Light, Medium, Heavy), weapon families with their own traits, two-handed and off-hand items, class-line proficiencies, crafting recipes per family, old saves mapped. Also from docs/IDEAS_PLAN.md: front and back rows set by the weapon (monsters default front; spitters, casters and breath users back); `requires_weapon` tags on damaging skills (a family or an exact weapon, by context; class-line defaults; the tag writes the "Needs gear" line); a Spell book combat command; spell book items (a learned spell stays in the book, no preparing; a non-caster who reads one gains the spell but casts it only with the spell book skill) and single-use scrolls; the element called ice everywhere (the old "frost" renamed in content, code, tests, docs and old saves); a check that every class can use its starting actives with its starting kit; counters (a counter status that strikes back on a dodged or received melee blow, see docs/CLASS_TREES.md). | G9 |
| G12 | **Monster design** | Monsters are a real threat from their own design, not just bigger numbers. Lines reach high levels (20–100) with new stages and identities. Skills matter more than stats. The far wilderness has rank A threats. XP pays a whole level only for a monster at least a tier above the character, and coin from drops keeps pace with level. Balance is measured against geared characters of each class, not starter kits. Also from docs/IDEAS_PLAN.md: monster categories (approved table), three mutation tiers, abilities gained on level-up, bird, dragon and ape lines, monster rows refined; class level and total level, stats kept on reclass, XP slowed gently by total level, the tier rule compared against total level, reclass cap kept until a 100-day check (approved by Daryl 2026-12-18). | G11 |
| G13 | **Skill rules** | Class skills vs core skills (Daryl, 2026-12-18): core is marked per skill by design; after leaving a tree its class skills stay greyed out with the reason and their passives stop; upgrades are kept for a return. | G12 |
| G14 | **Class tree rework** | Daryl-led design sessions start now (2026-12-18), one tree each, decisions written to the docs; built here: the elemental matrix (element x weapon family x tier). | G13 |
| G15 | **Out-of-combat casting** | Heals and buffs on anyone in the same place; CPU healers use it. | G14 |
| G16 | **Quests and goddess dungeons** | quests.yaml framework with trigger seeding for testing; goddess-made dungeons for the divine chain. | G12 |
| G17+ | **Special classes, races, pets** | One special class per quest; human and elf, then monster races; pets, then Living Weapon. | G16 |
| G18 | **Non-combat class trees** | Daryl-led sessions for the labour, social, noble priest and succession classes, built the same way as the combat trees in docs/CLASS_TREES.md. | G14 |

**Critical path:** G0 → G2 → G3 → G4 → G10. G1, G5 and G7 run beside it. G3 is the point to stop and play.

## Parallel work and owners

Up to five agents at a time, each primed for its role. Proposed roles and names are set when each starts.

| Track | Role | Takes |
|---|---|---|
| Engine | Game systems engineer | W1, W2 (engine side), W8 (engine side), G10 |
| Front end | Front-end engineer | W4, W5, the page side of W3 and W8 |
| Maps | Graphics and front-end engineer | W6 (the renderer is independent: world in, SVG out) |
| Design and words | RPG and narrative designer | Places and services content, the first hour, every command's description, the words that replace numbers |
| Quality | Balance and QA engineer | The browser checks, the scripted playtests, the balance harness at each milestone |

Dracene plans, writes the briefs, reviews every result and keeps this document current.

## Decisions (Daryl, 2026-12-03)

- **Visual direction: clean and futuristic**, in the spirit of the "system window" menus of VRMMO and hunter-system
  stories: translucent panels, crisp thin lines, cool glowing accents, clear type. The parchment option is dropped. The
  look is our own: no copied logos, fonts or screens. Mockups of a few takes on this direction come first (G1).
- **The player's own numbers stay visible (G6).** A player knows everything about their own character: stats, attack,
  armour, speed, hit points, mana, experience, resistances, skill values. What's hidden is the simulation's view of
  everyone and everything else (other people's power, drives, realm score, treasuries).
- **Decisions 2 to 6 below: the recommendations are accepted.**
- **Mockups chosen (2026-12-03): direction C, Tactical Frame**, for now. Following Seren's note, the first-hour screens
  get A's extra spacing and larger type.
- **Location questions answered**: see `LOCATION_MODEL.md` section 13.1 (generic homes, places named from land features,
  Sleep, player death later with resurrection, innkeepers, an in-game calendar).
- **The balance bar runs in days**, not beats.

## Decisions (Daryl, 2026-12-04, after playing the smithy errand)

- **First coin comes from odd jobs** (paid from the realm treasury within a daily wage fund).
- **NPCs don't rob players, for now.** Revisit once the core problems are fixed.
- **Players pay no rent or tax, for now** (food still applies). Behind a config switch so it can return later.
- **Starting coin goes up, as a temporary patch**, so the sim economy keeps moving instead of going broke by day 3.
  The real fix to the economy's drain (see Issues) comes later.
- **Feedback to act on:** the menus are hard to manage. It was hard to get to the blacksmith and not obvious what could
  and couldn't be done (G7 menus, G8 guidance). The player should be less bound by the beat: several interactions
  (looking, talking, browsing a shop, opening menus) should fit inside one beat, with time passing only for actions
  that take time (G9 time feel).
- **Players can buy healing potions from healers** (instant counter purchase). Before this, a player had no way to get one.
- **A rank F dungeon near the capital from day one**, so a new character can reach a dungeon they can enter without a
  long wait.
- **Fairness rule (Thane):** a dungeon the player has read off the board, or is walking to, is held for them for
  480 beats plus the trip, one hold at a time. CPU guild parties skip it.

## Decisions for Daryl (answered)

| # | Question | Recommendation |
|---|---|---|
| 1 | Visual direction: a parchment world with glowing System windows, or one dark interface? | Parchment with System windows. It separates the world from the System, which suits the inspirations. Mockups of both before deciding. |
| 2 | Inside a town: a list of places with a schematic map, or a walkable grid? | A list of places with a schematic. It's the text-game convention, quicker to use, and far cheaper to build. |
| 3 | Travel: real waiting, or a time skip that stops for events? | A time skip at a readable pace, stopping for anything that needs the player. |
| 4 | Hiding the simulation: fully, or with an optional "advanced" panel for players who want numbers? | Fully in adventure mode, with a debug switch for us. Revisit an advanced panel later. |
| 5 | Should CPUs follow the "same place" rule from the start, or after the slice? | After the slice (G10). It keeps balance stable while the player side is built. |
| 6 | Map style | Our own topographic renderer in the spirit of topo-scan, with a fantasy palette. |

## Multiplayer design (approved by Daryl, 2026-12-04)

Up to about 4 players in one world, not a massive multiplayer game. It builds on what's already there: inputs are
recorded per player and beat, instant actions carry a world-wide sequence number, the player view is built per
character, and combat has seats.

- **Time: the world runs until the next moment someone has to decide.** Each seated player's timed activity has an
  end point, and the world advances to the earliest one. That player chooses again, and everyone else's activities
  carry on.
  - A player only waits while another player is deciding, and sees "Waiting for Kai…". Instant actions (menus,
    talking, the counter) still work during the wait.
  - Players who step away hit a timeout and their character waits or rests (the stand-in rule), so nobody blocks the
    table.
  - In a shared fight, each player controls their own character's turn, using the seats combat already has.
- **To build, in order (after the single-player experience is solid):**
  1. Skip at world level, stopping at the earliest end point among all seated players.
  2. Player identity in the server (a token per seat), with changes to the world applied one at a time, in a fixed
     order.
  3. Live updates to every page (server-sent events or polling).
  4. Party features: travel together, a shared fight, trading. This ties in with companions travelling.
  5. Hosting for friends over a network, with sign-in.
- **Done now so we don't paint ourselves into a corner:** T3's skip stops at the earliest end point across every
  seated player (one seat behaves exactly as before), and a two-player test guards against shortcuts that assume a
  single player. Per-player state stays off the global session. The adventure/world mode is shared by the whole
  session.
- **Done (2026-12-04):** world-level skip and a two-seat test (a 4 h shift and a 12 min walk, with an identical replay).
- **Things in `session.py` that assume one player** (Thane's audit; fix in multiplayer steps 2 and 3):
  - Skips aren't serialised across HTTP calls, so two at once would double the world's speed. It needs one shared
    world runner.
  - `_state["queued"]`, `picks`, `enters` and `moves` are cleared wholesale after each beat, so a choice queued
    mid-beat by another seat is lost.
  - `_advance` holds `_lock` for a whole beat, so one seat's blocking fight stalls the other seats' calls.
  - The idle check ignores `enters`, so a queued dungeon entry counts as idle. This also affects World mode with one
    player.
  - `_progress`, `paused`, `answers` and `history` are global. Events leak across players, and `interact` appends to
    `history[-1]`.
  - The server has no player identity: `body.get("player", "p1")` lets anyone act as anyone. `DEFAULT_PLAYER` is "p1".
  - Any seat's prompt or interrupt stops the world for every seat. This might be right, but it's a design call for
    later.

## Risks

- **Balance.** Positions change who can serve whom. Keeping CPUs on the old rule until G10 contains this.
- **Performance.** Positions for about 700 people on the action clock is cheap, but travel and encounters for everyone
  isn't. Measure at G2.
- **Scope.** This is bigger than the playable stage. G3 is the point to stop, play and adjust before the rest.
- **One large page.** The split in W4 has to come before the menus, or parallel front-end work collides.

## Status

| Milestone | State |
|---|---|
| G0 checkpoint | done: 1008 passed, 26 skipped; committed as 73788fd (playable stage), 073f0a6 (map renderer), b757b19 (this plan). Daryl's hands-on test is still to come. |
| G1 page in direction C | built (Seren) and checked in a live browser (Lumi): clock, choices, dungeons, keyboard, Esc and Back, 375 px, the combat strip and room question pass. Not yet checked: abilities with greyed reasons, a refused choice, combat at 375 px, the potion's effect. Uncommitted, with the engine work. |
| G1 mockups | three directions done (Seren): A Pale Line, B Lumen Glass, C Tactical Frame, four screens each, on the canvas https://claude.ai/artifact/PNbfhgnh6k2wHXcGmFKMYV. Seren recommends C, softened with A's spacing for the first hour. Awaiting Daryl's pick. |
| G2 location model | design done and revised for Daryl's answers (Thane), committed 7c6b2e0; 15 engine tasks, 4 front-end, 3 map. Building: T1 model and saves, T2 calendar, T8 graves and ids (Thane, finishing); T3 places content and validator written by Wren, tests pass, determinism holds (to be confirmed by the full suite). From 2026-12-03 the team is 3 agents: Thane (Sonnet) and two Haiku agents, which take over Seren's G1 browser checks and Atlas's M1 named features. Section 13.2 questions: proceeding on the recommendations until Daryl answers. |
| G5 named features (M1) | done (Atlas, finished by Orin): rivers with seeded bends, hills, woods, marshes and ranges named on the map, fog hides names, 62 map tests. Committed 3ba7bbc. |
| G5 map renderer | prototype done (Atlas): `topomap.py`, 18 tests pass (rechecked by Dracene), about 90 ms per map on PyPy. Three palettes, fog, legend. Not yet: phone width (needs a scroll container or the region view), a text list alternative outside the SVG, rivers and roads, region and settlement scales, wiring into the page. |
| G3 vertical slice | **done** (52a303e, 5ca85f7, 7befb47, 79bdff2): smithy errand, odd jobs, dungeon discovery (board, rumours, starter rank F dungeon), player holds on dungeons, companions who come to you, potions at the infirmary, Main screen with a Dungeons card, combat. Daryl played a full dungeon run 2026-12-05. |
| G6 knowledge and hiding the sim | **done** (af41b61 and the next commit): hidden numbers, god view switch, words for dungeons and foes, knowledge growth (fog, Ask about, maps, field guides, bestiary), news from elsewhere. See docs/KNOWLEDGE_G6.md. Open: foe notes on a second fight and guide entries not seen live; a cleared dungeon leaves a gap until the next starter. |
| G4 | built (S0 to S9, docs/SERVICES_G4.md build notes); waiting for Lumi's live pass |
| G7 game menus | **done**: seven-slot bar with More sheet; Journal and goal line, Log, Pack, Equipment with compare, Party and People met, Rest, Help (content/help.yaml), Settings (client-side, light theme, text size), Save and load (3 slots, 2 autosaves, compressed trimmed copies under 1 MB). Daily trim in adventure play done 2026-12-10: world stays ~50 MB instead of growing ~180 MB a day; digests hold; events kept for the 4-day news window. Note: the fast-forward trim (240 beats) can drop minor wild rumours older than a day; one-line fix if wanted. Next: G8. |
| G8 guidance | **built 2026-12-11**: goal chain with buttons through the first hour, 10 starting classes with cards, party sorted by fit, run result card, new game, fallen state, help commands, Daryl's first-hour text and descriptions. Dungeon digest re-pinned to d65dfd0ce71abec0 (party order + run record keys). Open until two testers have played 30 minutes. |
| G9 time feel | **built 2026-12-12**: `time.durations` table, `arm_up` instant, Wait window with presets, Rest in the open at half rate and Rest until, new stop reasons (offer, hungry, levy, companions, goal), dungeon instance (`instance.py`; the party is away for the run's world time, 3 beats a room and at least 6, the world goes on without them, the result lands when they come out, the dungeon is occupied meanwhile), clock text without beats, rumour trim fix, Loading stall fixed (studio read retry). Scripted dungeon digest moved to `36711680a45bd527` (the run now takes world time); the others did not. See docs/TIME_G9.md. |
| Permadeath | next: every fall offers Continue your legend (a seeded wheel against the death chance) or Fade into history; the reclass reduction to the death chance stays (Daryl, 2026-12-18). |
| G10 | **built 2026-12-19** (docs/CPUS_G10.md build log, T0 to T16; A+B committed as 5254a96, T11–T16 committed after it): CPUs follow the same-site rule for every target kind and the venue (go, then do), CPU rest at inns, per-person random streams, a level of detail (`lod.py`: present, near, far; far people are scored less often, not placed, and lump four trade actions). 100-day bar on 3 seeds: G10 rules alone 26 of 27 checks against the pre-G10 tree (beta population +10.6%, limit 10%); level of detail on against off 27 of 27 at 21% and 83% far; region-by-region parity fails at day 100 only in the small regions the day-50 war cuts to 15 to 55 people. Population is about 7% higher and deaths outside famine days lower with the rules; Daryl keeps the current speed and death rate for now (no D6 meeting chance). **Budget not met**: a day costs 6.6 ms a person today and 27 ms at 4,900 people in the demo's seven regions; the far tier takes that day from 130 s to 76 s (83% far). Next levers if wanted: candidate lists kept across a window, a customer index for trade payments, worlds that grow by adding regions. |
| G11 | **built 2026-12-20** (docs/EQUIPMENT_G11.md build log, T0 to T18; committed in steps: 2ebcb56, 35f8ec2, 60b035d, 49ca794, then the smithy trade): 64 types of gear in 15 families with class lines, weights, hands, traits, rows (on), `requires_weapon`, the Spell book, scrolls and spell chests, counters, ice for frost, and the smithy trade: stock, a plain tier and made-to-order pieces at the smithy and workshop, a market that carries part of what the makers make at the maker's price plus a 10% tax, a floor that keeps pieces on the ground for the computers, and a stopgap of starting material for crafters until the labour classes (G18). Digests re-pinned; the 100-day bar holds against the G11 baselines. |
| Reclass at the guild desk | **built 2026-12-19** (Daryl: "do away with the trainer requirement for re-classing"; then "add the guild desk to every settlement", noble basic classes cost 100): a class is taken up at the guild desk by any character who qualifies for it, with no master to find. Every settlement has a desk: the guild hall in a city, the trainers' hall in a town, the town hall in a village (`places.yaml` service `reclass`, `reclass.desk_kinds`; a player and a CPU use their own settlement's). `learn_class` (`player_venue: desk`) and `train_with` (`venue: desk`) target a class (`class_to_take`, `src/worldgod/reclass.py`). A player must be signed on (the guild card, from an adventurers' guild; only the capital has one) and is offered every class they qualify for (not royal, not the brood's) and, greyed with what is missing, the next steps from the classes they have been in; one not signed on gets one row saying to sign on, and one away from a desk gets one row saying where it is. Time unchanged (`time.durations.learn_class`); the fee is the class's `training_cost`, except a noble basic class (caste noble, no prerequisites), a flat `progression.noble_basic_cost` (100); it goes to the region's guild, else its treasury. A CPU is offered every class it qualifies for and can pay for and the ordinary scoring picks. The trainers and their retired masters stay as people and gate nothing (`trainer_in_region`, `teaches`, `retirees.trainer_for` and the `teach_class` service are gone; Daryl: leave the trainers for now). Also: a skip no longer stops "hurt" when a class change only moves the most hit points they can have (it compares what is missing, `session._watch`); `economy.pooled` sums with `math.fsum` so CPython and PyPy agree at a limit that is met exactly (the scripted dungeon digest had split on `realm_below: grain: 200`). The three digests moved and are re-pinned. |

## Issues found during G0 to G2 (to schedule)

Found by Thane while reading the code for the location design (`LOCATION_MODEL.md` section 14 has all 12). The first
three were checked by Dracene.

- **A destroyed settlement deletes its purse** (`succession.py`, `del world.settlements[...]`): its coin leaves the world
  with no burn record, so the coin ledger can break.
- **Players' coin is drained by CPU trade**: `money.pay_from_locals` takes from every human with coin in the region,
  controlled characters included. The player shield covers only levies and famine.
- **Log off "in a town"** (`playerchar.log_off`) only checks that the region has a settlement, so a character on the
  open road can log off.
- The starting world has no enchanter, so `commission_enchant` has no provider.
- `marrow` and `deepwood` touch on the zone grid but are not declared neighbours.
- A 100-beat balance bar never reaches the slow clock (240 beats), so it no longer measures the economy.
- **The action menu names targets by raw id** (e.g. "commoner-capital-0-0"): the actions endpoint sends ids, not
  names. Fix with G6 (the player's view).
- **The create screen's clock shows "--:--"**: the session state has no time before a character exists. A small
  endpoint change (the new `time` block from T2 may already cover it).
- **The studio stops answering while it runs long batches of beats**, so the page sticks on "Loading" (fixed in G9: reads retry on a mid-beat dictionary change). Look at it with
  W8 (time feel), since fast-forward and travel will run many beats at once.
- **Three slow "full age" tests fail with RUN_SLOW=1** (`test_discord`, `test_dungeon_god`, `test_subsidy`): they
  expect strategic-clock events within 60 to 100 beats, which the timescale's slower clocks no longer give. They
  predate the location work (Thane checked with places and features switched off). Rewrite them in days.
- **Fixed during G0:** three tests looped `dungeons.expires_after` times, which became 2400 beats with the timescale
  change; one ran for over 25 minutes. Each now sets a short expiry of its own.
- **TODO (Daryl, 2026-12-04): the sim economy burns coin far faster than dungeons make it.** Deferred until the
  location and UI work is further along. Starting coin was raised from 10 to 50 as a temporary patch.
  - **Measured on demo with starting coin 50** (`coinflow.py 14`, which sums the coin ledger by reason):

    | | Coin |
    |---|---|
    | Endowment at start | 20,270 |
    | Burned, day 1 | 3,007 |
    | Dungeon loot minted, 14 days | **+111** |
    | Burned, 14 days | **−9,449** |
    | Called the levy to the banners | −7,640 |
    | Drilled new recruits | −564 |
    | Tightened control | −312 |
    | Bred a new brood | −302 |
    | Improved the town's walls and housing | −280 |
    | Kept the peace | −76 |
    | Left at day 14 | 10,932 |
    | Left at day 30 | 5,614 |

  - **Cause:**
    - Action costs (`effects.wealth`, `treasury_pay`) are burned by `money.burn`: spent "on the realm's costs", the
      coin leaves the world.
    - They were tuned when a cycle was a long stretch. Now a person acts every 12 beats, 20 times an in-game day, so
      lords call the banners about 545 times a day at 1 coin each.
    - Dungeon loot is the only thing that mints coin, but a standard dungeon holds about 25 coin, backed by its power,
      so it barely registers.
  - **Knock-on effects:**
    - The day-1 royal tithe moves people's coin into settlement purses. Governors pass 50% of everything above 20 to
      the king each day, so a settlement's purse ends up near empty (the capital's falls from 395 to about 30 by day
      14).
    - With starting coin 10, ordinary people were broke by day 3, so extort, theft and trade paid almost nothing.
    - Only realm treasuries refill, so odd jobs are paid from the realm's treasury.
  - **Fix options (recommended: 1 and 2):**
    1. Turn burns into payments: the banner levy pays the soldiers, walls pay the local builders, drilling pays the
       recruits, so coin circulates and stays conserved.
    2. Make dungeons a real source of new coin, especially once players clear them.
    3. Rescale action costs to the new timescale (quick, but the sinks remain).
  - **Check the fix** with `coinflow.py` and the 100-day balance bar.
- **Gear names are generic** ("Iron martial weapon", "Wool light armour"): the naming is shared with CPU gear. Give
  pieces proper names (longsword, gambeson) with G7 (menus).
- **TODO (Daryl, 2026-12-05): monster lines for the other wild kinds.** Only 3 of the 12 wild kinds (serpent, cat,
  elemental) belong to a monster line, so only they can turn up as a "stronger line" surprise in wild fights. Give the
  other kinds lines later.
- **NOW (Daryl, 2026-12-11): combat feel**, see docs/COMBAT_FEEL.md. Comes before the G8 playtest. (Equipment paper-doll done, 5485ac3.)
- **TODO (Daryl, 2026-12-10): write the missing descriptions** listed in docs/DESCRIPTIONS_TODO.md (abilities, craft verbs, services, glossary, first-hour text).
- **DONE (Daryl, 2026-12-05; built 2026-12-11, combat-feel step 4, numbers in docs/COMBAT_FEEL.md): no stat requirements on skills or classes.**
  - **The rule:**
    - A skill is learned by being the right class at the right level. Skills that need another skill first stay as
      they are.
    - Basic classes have no requirement (already true).
    - Advanced and epic classes need only a prerequisite class reached to a level.
    - Special classes keep their own rules.
  - **Today:** 670 of 703 skills need a stat. A blademaster's own Blade Mastery needs STR 16, so a new character can
    go without it. All 43 advanced and epic classes with prerequisites also need stats.
  - **Work:**
    - Drop the stat check in `skills.learnable` and in the class change checks.
    - Remove the `requires:` stats from skills.yaml and the `stats` part of class prerequisites in classes.yaml.
    - Update the "locked" reasons and the "Learn a class" refusals.
    - Rewrite the tests that expect a stat lock.
  - **Cost:**
    - Every character, CPU included, learns skills sooner, so all three digests move: re-record them once, on purpose.
    - Rerun the 100-day balance check and retune dungeon and monster strength if fighters come out too strong.

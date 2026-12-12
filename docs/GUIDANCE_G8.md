# G8: Guidance (audit and plan)

Status: audit and plan by Thane, 2026-12-10. Nothing is built. G8 in GAME_PLAN: "The first hour is written and playable; the goal line is
always shown; every command has its description; a new player tester can play 30 minutes without asking a question."

How this was found, and what it is not:

- **The first hour was played through the engine functions the studio's player routes call** (`session.create_character`, `player_view`,
  `skip`, `interact`, `answer_offer`, `set_party`, `queue_enter`, `combat_act`, the menu views), adventure mode, seed `starter`, scenario
  `none`, and again on seed `age` with the studio's default scenario `blacksmith` (same first steps). A Blademaster (the first class on
  the create screen) was the main run; a Swordsman and a Conjurer were played for the fight screen and the starting skills. Every
  answer was read the way the page reads it: the goal, the menu rows, the refusal and next step, the log.
- **No browser was used.** I did not start the studio or open the page; what the page draws is read from `player/*.js` and the css, and
  where I say "the page shows" it is that reading (the Main screen's first rows were reproduced by running the page's own filter on the
  engine's menu). Everything below marked *page* needs a look in a browser at 375 and 1280 px before it is called done.
- Real time of the played hour: the engine ran the whole path (sign-on, a companion, the walk, a cleared rank F dungeon) in under 5
  seconds. In game time it is 02:30 on day 1, about twelve clicks. How long a first-time reader takes is for the tester session to measure.

## 1. What "done" means for G8 (checkable)

1. **A scripted new-player test** (`tests/test_first_hour.py`) follows only the goal line's own step, from character creation to the first
   cleared dungeon and then to a sensible next goal, with no other knowledge: every goal on the way names a step that is a button (never a
   bare note) and each press moves the goal on. It fails if a goal ever points at a dungeon the character cannot enter by rank.
2. **The goal line is never empty and never wrong** in the states of section 4.3, each one a test.
3. **Every command row says what it does**: all 77 player-visible actions, every service, every combat command and every ability the
   character has, in one plain sentence, shown on the row (section 3). A content test lists any without.
4. **A new tester plays 30 minutes without asking a question** (the scripted session in section 8, watched, with the questions they do
   ask written down; each one becomes a fix or a Help line).

## 2. The first hour as played

Times are in-game. The character starts at 00:00 on day 1 in the Capital's Square, with 50 coin, a basic weapon and armour worn, rank F, level 3.

| # | What the player does | What the game says | Where a new player is stuck, confused or guessing |
|---|---|---|---|
| 0 | Opens the play page with no session | "No session yet. Start one in the studio first." and an "Open the studio" link | **Dead end for a tester.** The page cannot start a game; the studio needs a seed and a scenario chosen, and `TESTING_GUIDE.md` still describes the old action menu and "Next beat". |
| 1 | Create screen: a name and a class from a list | Hint: "Only combat-caste classes are offered, since they are the ones that can enter dungeons." One-line class description. | **The list is 23 classes, alphabetical, and starts with Blademaster, an advanced class** (13 of the 23 are advanced, with level prerequisites a level 3 character does not meet). A Blademaster or Conjurer starts with only a passive identity skill and **no active ability at all** (the fight screen shows nothing but "Strike"); a Swordsman starts with Sword Strike. The page shows no tier, no gear, no "good for". "Combat-caste" is jargon. |
| 2 | Looks at Main | Goal line: "Next: Sign on with the adventurers' guild" with a Walk button (18 min). Good. | It is midnight. The page shows the time but **nothing says why most doors are shut** (market, smithy, infirmary, fields open at 08:00; the guild hall, inn, gate and temple never close). On a phone (under 760 px) **the clock cell is hidden by the css**, so the in-game time is not shown at all. |
| 2b | Reads "What you can do here" | The first row is **"Take off Iron martial weapon"**, then "Take off Wool light armour", then locked rows ("Ask someone to come along: fighters are asked at the guild hall or an inn"). (*page*: reproduced with the page's own `inPlace` filter.) | The pack's equip/stow verbs are "anywhere" verbs, so they head the Main card; the first thing offered to a newcomer is undressing. Weapon and armour are named "Iron martial weapon" and "Wool light armour": material plus category, not item names. |
| 3 | Presses Walk | "Tess sets out for The Wandering Company of Zunda in Capital, less than an hour." / "...arrives..." | The hall is "The Wandering Company of Zunda" and the guild is "Adventurers' Guild of Capital"; the street names are Fearkys and Zunda in a city called Capital. Three names for one thing; no sentence tells the player that the hall *is* the guild. |
| 4 | Sign-on card (Review, then Sign on) | A card listing five things the guild gives, "it costs nothing". Good. | None. |
| 5 | Goal: "Hear of a dungeon" (a button: read the notice board, no time passes) | "Tess read the notice board in Capital: posted: Spider Hollows (rank F, a party of 2 to 6), about 1 h 36 min away; Maw's Lair (rank A, a party of 2 to 6), about 15 h 6 min away." | Good. The Journal/Dungeons say "A fair fight for your rank" and "Far beyond your rank: you would not come back". |
| 6 | Goal: "Find companions: a dungeon takes 2 to 6" | The step is a **note, not a button**: "the adventurers at this hall can join you (take them along from the party screen)". | The goal has no button, and says "party screen" where the bar says "Party". **The Party window offers the 8 highest-level people** (`party.candidates` sorts by level, highest first, and cuts at 8): all level 50, "looks far beyond you". The level 3 to 5 adventurers of the guild roster (about 60 of them) are not in that list; they are in the Dungeons window, under a different label ("on the guild roster · in Capital · 18 min away, can be sent for"), 70 rows, unsorted by level, with no advice on whom to pick. |
| 7 | Asks a companion along | "Tess takes Jurkor Wuwick along. Jurkor Wuwick is on the way, about 18 min." | **The goal does not move**: still "Find companions", still a note, while the companion walks to the hall (the party count ignores someone on the way). Nothing says "wait 18 minutes", and no Wait step is offered. A tester asks the same person again or wanders off. The player is standing in the guild hall and told the companion is "18 min away" (the person's home). |
| 8 | Waits (3 beats) | "Jurkor Wuwick catches up with Tess." | Then the goal is **"Travel to Maw's Lair, rank A" with the note "Train until you reach rank A"**. This is a bug in `journal.goals`: it takes `dungeons[0]` when none is enterable *right now*, and the list's first entry is the rank A lair. The right goal is Spider Hollows (1 h 36 min). The Dungeons window's own step for it is correct; the goal line is wrong, and it is wrong on every screen. |
| 9 | Presses the dungeon's travel step | "Tess sets out for Spider Hollows, about 2 hours." / "arrives". At 02:24, Day 1. | The goal now reads "Go into Spider Hollows, rank F" with a **note**: "Choose the companions and the run in the Dungeons window". Not a button. The Dungeons window and the Main dungeons card do have Enter. |
| 10 | Enters; answers three room questions: "fight or retreat", "open or skip the chests", "fight or retreat" | Each is a button row. The goal line says "Your choice in the dungeon". | Neither says what happens: what retreat costs, what skipping chests loses, that the camp kit is used up. The fight itself is resolved with no turn for the player (with a level 50 companion, every room ends in one round; with level 4 companions, one and three rounds). **CORRECTION (G8 build): this was wrong.** A seated player does take their own turns in a dungeon fight (`expedition.run` uses `combat.seated_controllers`); my script miscounted turns. The player acts whenever the foe is alive on their turn, and a strong companion can end a room before it comes round. |
| 11 | The run ends | One log line: "Tess enters Spider Hollows, rank F: cleared." The skip answers `stopped_because: hurt, "they were hurt"` although the character is at full hit points. | **No summary.** Coin went from 50 to 67.2 and experience from 124.2 to 124.4; nothing says so. No loot, no chest contents, no "2 more rank F clears to reach E" (that line is in Status only). The "hurt" stop is false: hit points were -1 ("untouched") before and a number after (`session._watch`). |
| 12 | Looks for the next thing | Goal: "Travel to Maw's Lair, rank A" again (see 8). Location: no site, no place, "Plains north of Capital". | After a **clear** the character stands in open country with no place; after a **retreat** they stay at the mouth. The goal line has no "go back to town". Exits are zones with names like "River Faithen, off reach 6" ("reach" is a content term). The Wait offer "until morning" is the only time control. |
| 13 | Wants coin or gear | Nothing in the goal line, ever. Menu refusals show it ("Earn coin with odd jobs: walk to the inn"). | Coin and gear are **not in the goal chain at all**. The hunt at the gate (the only fight the player actually plays: a wisp, two ember dust, 12 coin of loot) is never suggested; the smithy's "Improve gear" costs 95 coin ("paid when it's ready, ready in about 8 h 24 min") for a character with 50; "Learn a class" and "Treat wounds" show a blank price. W7's "buy something to drink or eat" has no system behind it (there is no food). |
| 14 | Falls in a fight | The page goes to the create screen: "Your character has fallen. Create another to continue." | **No cause, no summary, no way to read the log.** The engine keeps the grave (`world.graves`: cause, where, level, what was carried) and the death line, but `player_view` returns only `{"fallen": true}`, and the Log and Journal answer "this player has no character in play". The player cannot learn what killed them. |

What works well and should be kept: the sign-on card, the notice board line, the walk and arrival lines, refusals with a next step, the hunt
preview ("may meet", "may leave", "you can break off the fight on your turn, and nothing is lost"), Help's "Your first dungeon" guide, and the
fact that the goal line exists on every screen at all (section 4.3).

## 3. Command descriptions

Counted from `content/actions.yaml`, `places.yaml`, `abilities.yaml`, `help.yaml` and the page scripts.

### 3.1 Actions (the menu)

| Group | Count |
|---|---|
| Actions in `actions.yaml` | 266 |
| Hidden from an adventure player (fight 149, realm 27, scholar 7, crime 5, npc 1) | 189 |
| **Player-visible** | **77** |
| of these with their own `help:` sentence | 38 |
| ... with only the one shared craft group line | 35 |
| ... with no description at all | 4 |
| of these with a button verb (`verb:`) | 77 of 77 |

- **The four with nothing:** `trade_grain`, `trade_iron`, `sell_held`, `travel_trade` (the trade verbs; a trader class only).
- **The 35 sharing one sentence** ("Make gear or goods from the stock your region holds. What you make lies in the region until someone
  takes it up."): every `craft_*` verb (`craft_mythril_weapon`, `craft_belt`, `craft_amulet`, ...), `enhance`, `enchant`, `brew_healing_potion`,
  `make_camp_kit`. A crafter sees thirty-five rows with one sentence.
- **The important finding: the 38 written lines never reach the player.** The engine puts `help` on every menu row (`refusals.for_entry`), and
  **no page script draws it** (the only `help` use in `player/*.js` is the Rest window). The place screen and Main show verb, cost and time;
  the Help window has terms, keys and guides, and **no commands section** (`help.view` returns `terms`, `keys`, `howto`; the G7 plan listed
  `commands` and it was not built). So today the player sees 0 of 77 descriptions.
- Existing lines are good (plain, say cost and effect). Weak ones: `read_lore` ("It is used up" is the only effect), `hunt_wild` (long; the
  preview card says it better), `work` ("Take odd jobs for whoever runs the place" does not say the wage).

### 3.2 Places and services

- Place kinds: 15, all have a description. Good.
- Services (`places.yaml services:`): **10, none with a description**, only a label ("Rent a bed", "Improve gear", "Learn a class", "Treat
  wounds", "Stop playing here", "Join the guild", "Train with the guild", "Sell loot"). Three of them (`enlist_guild`, `train_guild`,
  `sell_loot`) have no action and are placeholders the page never shows.
- Two service rows show a **blank price**: "Treat wounds" and "Learn a class" (the price depends on what is missing or on the class and is
  worked out only when chosen). "Improve gear" shows "95 coin, paid when it's ready" with no word that the character must come back.

### 3.3 In a fight and a dungeon (page)

- Fight commands: "Strike X" (shows how hurt the foe looks), "Brace" (**has** a line: "Guard until your next turn"), "Drink a potion" (no
  amount healed), "Retreat" (**no line**: not what it costs, not that a hunt loses nothing but a dungeon run is left), abilities (label and
  mana only).
- **Abilities: 125 in `abilities.yaml`, 63 with no description**, among them player ones: `power_strike`, `quick_knife`, `arcane_bolt`,
  `hex`, `mend`, `shove`, `shield_bash`, `smite`, `firebolt`, `frost_lance`, `pounce`, `holy_word`. Even those that have one are not drawn:
  `screen_combat.js` never reads `description`. Skills are better: all 939 have a description (shown in the Skills window).
- Dungeon room questions ("fight or retreat", "open or skip the chests", "use or keep the camp kit") are bare option words with no consequence.
- Status words in the log ("Tess is slow for 2 turns", "bloodied") are explained nowhere.

### 3.4 Menus, windows and the glossary (page)

- The bar's seven slots and the More sheet rows have a one-line blurb each. **Incomplete:** the Settings row says only "Your character: log off,
  log back on, give it up"; the window also holds Display (text size and colours), which a tester looking for a bigger font would not
  guess is there.
- Help has 49 terms. Words the page uses that are **not** in it: might, dodge, critical chance, resistances (the Status window's combat
  values), levy (shown on the sheet), hunt, stand-in, slow, bloodied/hurt/unhurt (the fight's words), reach (a place name), zone, ward (is
  there), "beat" (is there; the page also shows "beat N" in the clock).
- The G7 plan's "what is this" links on terms in the sheet and goal line were not built: `data-term` exists only inside the Help window.

Count to fix, in order of players' exposure: **4** actions with no line, **35** crafts with a shared line, **10** services with none, **63**
abilities with none, **about 10** glossary terms missing, plus **drawing** `help` and ability text on the rows (all three screens).

## 4. The goal line

### 4.1 Where it comes from

`journal.goals` (engine, view only) orders the next steps; `player_view.goal` is the first; `shell.js renderHeader` draws it in the top bar and
overrides it for the states the engine does not know (a prompt, a timed run, sleeping, a trip, a shift, a fight). The bar is outside every
window, so it is on every screen structurally (also checked: no css hides it; at under 760 px the *clock* cell is hidden, the goal is not).

### 4.2 Rules in `journal.goals`, and their faults

1. Busy (a shift, a trip, asleep): no goal (`[]`), the page says what the character is doing. Fine.
2. A waiting offer (not the sign-on): "Answer the offer waiting for you". Fine.
3. Hurt below 60%: "Mend your wounds" with a step. Fine.
4. A ready commission: "Collect your X". Fine.
5. Sign-on required and not done: "Sign on". Fine.
6. No dungeon heard of: "Hear of a dungeon" (read the board). Fine.
7. **A dungeon is known:** party short, then "Go into X", else "Travel to X", using `first = the first enterable, else dungeons[0]`.
   **Faults: (a)** `dungeons[0]` can be a dungeon far above the character's rank (the rank A lair), and the step is then the note "Train
   until you reach rank A": this is the goal after the companion arrives and after the first dungeon is cleared. **(b)** "Find companions"
   does not see a companion who is on the way. **(c)** "Go into X" has a note, not a button. **(d)** Nothing after a clear: not "go back",
   not "sell", not "rest", not the next rank F dungeon, not "hunt for coin".
8. Nothing else to do: "The guild board might have work" (read the board, or walk to the hall). Fine, but it is the *only* idle suggestion,
   and it fires only when rules 1 to 7 have nothing, which the faults above prevent.

### 4.3 State matrix

Checked in the engine (and the page's `renderHeader` order read); the page column is not browser-verified.

| State | Goal line says | Verdict |
|---|---|---|
| No session | "Start a session in the studio" | Present; dead end for a tester (needs the studio) |
| Create screen | "Create your character" | Present |
| Just arrived | "Sign on with the adventurers' guild" + Walk | Good |
| Signed on, no dungeon heard of | "Hear of a dungeon" + button | Good |
| Dungeon known, party short | "Find companions: a dungeon takes 2 to 6" (note) | Present, no button |
| Companion on the way | same as above | **Wrong** (should wait) |
| Companion arrived | "Travel to Maw's Lair, rank A" | **Wrong** |
| At the mouth | "Go into Spider Hollows" (note) | Present, no button |
| In a dungeon (room question) | "Your choice in the dungeon" | Present; does not say what is asked (the window does) |
| In a fight | "Your turn in combat: Tess" | Present |
| A prompt (level-up pick) waiting | "Answer the choice waiting for you" | Present |
| Walking, shift, asleep | the activity and the time it ends; Stop | Present |
| After a cleared run | "Travel to Maw's Lair, rank A" | **Wrong**; and no place |
| After a retreat | "Go into Spider Hollows" | Acceptable, but no "go back" or "rest" |
| Hurt (under 60%) | "Mend your wounds" | Good (only when no unsigned/offer goal precedes it) |
| After death | "Your character has fallen. Create another to continue" | Present; **no cause, no log** |
| No goal (engine returns none: a world with no places) | "Choose what to do next" | Present (page fallback) |
| Fast-forward / world mode | "Advance a beat: X is chosen" | Present; uses the past-tense log label (world mode only) |
| Phone width | bar present; **clock hidden** | Goal present; clock missing |

## 5. Proposed first-hour path

The same systems, in the order a newcomer needs them. Each line is a goal, the button on it, and what the game says in the log (the log
lines are the existing ones unless marked **new**). New text is System voice, short, no numbers the character does not know.

| Step | Goal line (and button) | What the game says |
|---|---|---|
| 0 | Start screen: "Start a new game" (button) | **new**: one line saying what the game is and that a first game takes about 10 minutes |
| 1 | "Choose who you are": 10 basic classes as cards (a line, what it wears, "good for"); advanced ones are not offered | **new**: a fixed "You start in Capital at midnight with 50 coin and a basic kit of your class." |
| 2 | "Sign on at the guild hall" (Walk, 18 min) | **new**, once, in the log: "The guild hall, inn and gate never close. Shops open at 08:00." |
| 3 | "Sign on" (card) | existing card; log "You are signed on. The guild hall is where dungeons are posted and loot is sold." (**new** second sentence) |
| 4 | "Read the notice board" | existing board line; add the word "fair" or "far beyond" per dungeon |
| 5 | "Take one or two fighters along" (opens Party; people near your level first, marked "suits you" or "far beyond you") | existing |
| 5b | "Wait for Shoria Kinford (18 min)" (Wait) | **new**: "Shoria is on her way." |
| 6 | "Travel to Spider Hollows (1 h 36 min)" (Walk) | existing |
| 7 | "Go into Spider Hollows" (Enter button, party and choices set) | existing; room questions get a consequence line each (**new**) |
| 8 | The run | **new**: a result card: "Cleared Spider Hollows. You got 17 coin and a little experience. 2 more rank F dungeons to reach rank E." |
| 9 | "Head back to Capital (1 h 18 min)" (Walk) | existing |
| 10 | "Earn coin: hunt near the gate" (Walk, then the hunt) when coin is under what the next useful purchase costs; else "Spend it: improve your gear at the smithy (opens 08:00)" | existing; the hunt result and the loot sale lines |
| 11 | "Rest at the inn" when hurt or after 20:00; otherwise the next rank F dungeon | existing |

From step 9 on the goal rules need a small chain (section 6, M2): after a run go to town; with loot, sell it; with low coin, hunt; with
coin and a smithy open, improve gear; hurt, mend; night, sleep; else the next dungeon the character can enter by rank.

## 6. Changes, grouped by size

"Digest" says whether the change can move a pinned digest. The 30-cycle and age-check runs have no player; the dungeon run has a scripted
player that picks the first eligible menu entry not in `SERVICES_SINCE_G4`, so **any change to which entries a player's menu has, or their
order, can move the dungeon digest**; read-only views and text cannot.

### Small (a sentence, a rule or a line; each under a day)

| # | Change | Where | Digest |
|---|---|---|---|
| S1 | Goal picks a dungeon by rank reach: the nearest enterable-by-rank one; never a dungeon above the character's rank (the rank A lair is never a goal) | `journal.py` | none (view) |
| S2 | Goal sees a companion on the way: "Wait for X (18 min)" with a Wait step | `journal.py`, `playerview` | none (view) |
| S3 | A step kind the page can press for "open the Party window" and "Enter the dungeon" (today `info`) | `refusals.py` (kind), page `core.js stepButton` | none |
| S4 | Four missing action lines (`trade_*`, `sell_held`, `travel_trade`); ten service lines; about ten glossary terms; complete the Settings blurb | `actions.yaml`, `places.yaml`, `help.yaml`, `index.html` | none (not hashed) |
| S5 | Draw `help` under every action row (place, Main, Actions) as a second small line | page `screen_location.js` | none |
| S6 | Keep the pack's equip/stow verbs out of Main's "What you can do here" (they live in Equipment) | page `screen_main.js` | none |
| S7 | Create screen: offer the 10 basic classes only (a flag in `creation.options`), default Swordsman, show tier and what the class wears | `creation.py`, `screen_start.js` | none |
| S8 | Fix the false "hurt" stop: compare hit points through `healing.wounds`, not `person.hp` (-1 means untouched) | `session._watch` | none (skip is not run by the digests) |
| S9 | Give the phone bar the time (a small clock in the goal cell) | css, `shell.js` | none |

### Medium (a view and its page; two to four days)

| # | Change | Where | Digest |
|---|---|---|---|
| M1 | **A result card for a run**: coin, experience, loot, chests, rank progress, shown once when the run ends and kept in the Journal's Log. Computed from before/after numbers in the session, not new events (events are hashed) | `session.py`, `story.py`, page | none if no event text changes |
| M2 | **The goal chain after a run** (section 5, steps 9 to 11): return to town, sell, hunt for coin, improve gear, rest, next dungeon, each with a step. Idle suggestions rotate by need, not only "The guild board might have work" | `journal.py` | none (view) |
| M3 | **Companion order and labels**: people near your level first; "suits you / far beyond you / far below you"; in one list instead of two (the Party window and the Dungeons window both show the roster) | `party.candidates`, `people.party_view`, page | none: only called for controlled people (`agents.py:82` returns `[]` for others) |
| M4 | **A command text for every combat command**: ability descriptions (63 to write), Retreat, potions with amount healed, the three room questions with consequences, drawn on the rows | `abilities.yaml`, `screen_combat.js`, combat view | none (text); the view adds fields |
| M5 | **The fallen screen**: name, class, level, where, cause, what was carried, from `world.graves`; with "Make a new character" and a note on whether a grave can be restored. The Log stays readable | `session.player_view` (fallen block), page | none (view) |
| M6 | **Help gets a Commands section** (the 77 actions by where they are done, with cost and time) and "what is this" links from the sheet, the goal line and the fight | `help.py`, page | none |
| M7 | **A starting card and a few "System voice" lines** at arrival, at the first hall, after the first board (the text in section 5) shown once each, kept in the log | `session` (once-flags on the person, controlled only), content | none if kept in the story store, not the events |

### Large (decisions first)

| # | Change | Why it is large | Digest |
|---|---|---|---|
| L1 | **Start a game from the play page** (and a seed chosen for a tester, default scenario) so a tester never opens the studio | The page starts a session today only through the studio; needs a route, a choice of scenario, and a decision on which world a tester gets | none |
| L2 | **Make the first dungeon a fight the player plays**: today rooms resolve in one to three automatic rounds and the player only answers "fight or retreat"; with a level 50 companion the run is a walkover and gives 0.2 experience | A design change to dungeon combat, not guidance: the player would take turns in room fights, or companion strength would be capped for a rank F run | **moves the dungeon digest** (new `f02f...`) if it changes resolution |
| L3 | **Start at a better hour** (a character who arrives at 08:00 sees the whole town open) | Day 1 starts at beat 0 = 00:00 in every world; moving it changes every digest. A cheaper answer: S4's line and a "Wait until morning" step | **moves all digests** if the clock changes |
| L4 | **Food and drink** (W7 says "buy something to drink or eat") | There is no food system | sim change |
| L5 | A real tester session: script, observer notes, the 30-minute pass | Needs Daryl and a person; the output is the fix list | none |

## 7. Tests

1. `tests/test_first_hour.py`: from `create_character` follow only `player_view["goal"]["step"]` and the answers it needs (sign-on, a
   companion from the first Party row, waits) to a cleared Spider Hollows and a goal after it. Assertions: every step is a button kind; the
   goal never names a dungeon above the character's rank; the goal changes after each press; the goal after a clear is a town step.
2. `tests/test_goal_states.py`: the table in 4.3 as assertions (companion on the way, arrived, at the mouth, after a clear, after a retreat,
   hurt, night, after death returns a `fallen` block with a cause).
3. `tests/test_help_commands.py`: every visible action, every service and every ability a class offers at level 1 to 10 has a description,
   and the menu row's `help` is what the Help window lists.
4. `tests/test_party_order.py`: candidates sort by level distance, and a level 3 newcomer sees guild fighters of level 3 to 6 before level 50.
5. The three digests after each slice (the dungeon one after any menu change), then the full suite.
6. Browser at 375 and 1280 px for the page items (S5 to S7, S9, M1, M3 to M6): the goal line on each screen, the result card, the fallen
   screen, and the Main card's first rows.

## 8. The 30-minute tester session (G8's final check)

A script for one tester and one observer: no help given; the observer writes down every question and every pause over ten seconds.
Tasks, in order, none naming a button: make a character, "get into your first dungeon", "find out what you got", "earn some coin",
"get better gear", "stop playing and come back". Done when the question list is empty or each question is a fix in section 6. Daryl runs
the first session himself.

## 9. Decisions needed from Daryl

1. **Which classes does a new player choose from?** Today 23 combat-caste classes, 13 of them advanced, listed alphabetically; an advanced
   class starts with no active skill. *Recommend:* the 10 basic classes only (Swordsman, Pikeman, Sentinel, Brawler, Reaver, Skirmisher,
   Duelist, Conjurer, Warder, Enchanter), Swordsman the default, with a card each; the rest are reached by training. *(S7)*
2. **Should a newcomer be able to borrow a level 50 captain for the first dungeon?** Today the Party window offers the 8 highest-level people
   and the dungeon is cleared in one round with 0.2 experience. *Recommend:* sort by closeness to your level and label the rest "far beyond
   you", so a borrowed captain is a visible choice, not the default; keep the option (it is a strong tester shortcut). *(M3)*
3. **Is the first dungeon meant to be played, or watched?** The player answers three questions and (correction: yes, takes their own turns when the foe is alive on their turn).
   *Recommend:* decide before G8 closes, because the first-hour text depends on it. If played, that is L2 and the dungeon digest moves; if
   watched, the result card (M1) must make it feel earned (loot, chests, who did what).
4. **What happens to the character after a clear: stay in the zone, or return to the mouth?** Today a clear leaves them in open country with
   no place and a retreat leaves them at the mouth. *Recommend:* always at the mouth, so "Walk to Capital" is one obvious step. *(engine,
   `expedition`/`locations`; digest check needed because it changes where a controlled character stands)*
5. **Where does a tester start the game?** Today only through the studio. *Recommend:* a "Start a new game" button on the play page
   (default seed, scenario `none`, adventure mode), the studio stays for designers. *(L1)*
6. **The midnight start.** The first shops open at 08:00. *Recommend:* keep the clock (changing it moves every digest) and tell the player
   once, with a "Wait until 08:00" step on the goal line when nothing else is open. *(S4, M2)*
7. **Is "buy something to drink or eat" still in the first hour?** W7 says so; there is no food. *Recommend:* drop it, and use "buy a healing
   potion" as the first purchase (8 coin).
8. **Who writes the words: the 63 ability lines, the 35 craft lines, the ten services, the glossary additions, the six first-hour lines?**
   *Recommend:* I draft them in the System voice from the content's own words, and you read the first twenty and the first-hour text before
   the rest, as for the glossary in G7.
9. **How much to explain on the result card?** *Recommend:* coin, experience, loot, chests, who fell or was hurt, and the rank progress
   line; no hit-point or power numbers.
10. **Is the tester session the exit test for G8, with you as the first tester?** *Recommend:* yes; the 30-minute pass in section 8, and
    G8 is not closed until a second person has played it.

## 10. What I have not verified

- The page was not run. Everything about what is drawn (Main's first rows, the hidden clock on a phone, the fight screen's text, the Settings
  blurb, the fallen screen) is from reading the scripts and css, plus the engine's rows run through the page's own filter.
- I did not play a character to death in a fight (no fight in the first hour could kill one); the fallen state was produced by calling
  the engine's own death step (`succession._die`) on the character, and read back through `player_view`, `log_view` and the menu views.
- Only seeds `starter` (scenario `none`) and `age` (`blacksmith`) were played, one region; a world where no dungeon is posted for a
  newcomer was not tested (`TESTING_GUIDE.md` says the dungeon god can take 720 beats).
- The cause of the false "hurt" stop is traced (hit points -1 before, a number after); that nothing else sets `hurt` was not checked.
- The two playable classes beyond the first dungeon (spells, skill picks at level 4 and 5, the class change) were not played.
- Claims that a change "cannot move a digest" follow from the digests hashing events, power, faction, region, experience, treasuries and
  the pressure score, and from the player-only call sites read above; each slice must run them.

## Daryl's decisions (2026-12-10)

All recommendations accepted, except:
- **Q3:** the first dungeon is **played**. The player takes turns in it, and the dungeon digest is expected to move. Re-pin it once, with the reason.
- **Q8:** Daryl writes the words. Keep every item that needs a description in `docs/DESCRIPTIONS_TODO.md`, grouped by kind, with its id and where it shows, and leave the in-game text empty until Daryl fills it in. It is on the to-do list in GAME_PLAN.

## G8 build, engine side (Thane, 2026-12-10): what was done, and the digest re-pin

- **Dungeon digest re-pinned once: `f02fb81ca861afc3` -> `d65dfd0ce71abec0`** (the run still clears at beat 792, `turns=3`). Two causes, found by turning each off
  in turn: with both off the digest returns to `f02fb81ca861afc3`; with only the first on it is `eb33bf90631e5c53`.
  1. The party list is now sorted by closeness to the player's level (followers first). The scripted dungeon player takes "the first companion on the list who
     is here", so it now takes a different companion and the run differs. That is the intended change (item 4).
  2. The finished expedition record gained four read-only keys for the result summary (`xp_by`, `hurt`, `coin_by`, `kept`), and the dungeon digest hashes that record.
  The false "hurt" stop fix (`session._watch`) was tried alone and did not move it. The 30-cycle digest `e49d315290805e39` and the age check held.
- The dungeon was already played for a seated player: nothing in the combat flow needed to change. The first dungeon is played by following the goal line.
- A cleared dungeon's site is removed by design (`close_dungeon_site`), so "return to the mouth after a clear" is not possible as written: the goal line gives
  "Head back to town" with a walk button instead. A retreat still leaves the character at the mouth.
- New: `creation.starting_cards`, `session.new_game` and `POST /api/session/newgame`, `runsummary.py`, the first-hour lines (`help.yaml first_hour`, empty), `help.commands`, a
  description field in the combat view's ability list, `docs/DESCRIPTIONS_TODO.md`, `tests/test_g8_engine.py`.

- **After a clear (2026-12-10):** keep "Head back to town". A cleared dungeon stays removed from the map; don't return the character to its mouth for now.
- **Dungeon digest and the interpreter (2026-12-11):** the pinned d65dfd0ce71abec0 is the CPython value. PyPy gives 2130689a660d9b74 for the same run (one float unit apart, as with the snapshot test); both are unchanged by combat-feel step 1.

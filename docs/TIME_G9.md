# G9 Time feel: audit and plan

Status: BUILT 2026-12-12 (see "Built" at the end; the sections below are the original audit and plan). Goal (GAME_PLAN, G9): the play page shows only the in-game clock; actions have durations; "Wait" and "Rest until" replace "Next beat"; fast-forward stops for anything that needs the player. Earlier feedback: looking, talking, browsing a shop and opening menus fit inside one beat, and time passes only for actions that take time.

Facts used below: a beat is 6 in-game minutes (5 s real); a day is 240 beats. Adventure mode: the world waits for the player. World mode (designer): "Advance a beat", auto-advance.

Much already exists: instant `interact` (T3), timed `skip` with stop reasons, the clock header, "Stop after this stretch", the Rest window, hour-based wait presets. G9 is mostly removal of beat language, a duration table, new presets, and more stop reasons.

## (a) Where the page still shows beats or real time

| Where | What it shows |
|---|---|
| `core.js` `WG.clockOf` | "Day N, HH:MM (beat B, X min Y s of real time)". Feeds the three places below. |
| `shell.js:105`, `index.html:59` | Clock box line "beat 110". |
| `shell.js` clock cell title | The `clockOf` string on hover. |
| `shell.js:395` | Log header: "Day 1, 11:00 (BEAT 110, 9 MIN 10 S OF REAL TIME): FOR YOUR CHARACTER". |
| `screen_start.js:98` | Session message uses `clockOf`. |
| `shell.js:410` | World mode only: "That beat took X s". |
| `index.html:177` | "Choose one action. It happens in the next beat." |
| `index.html:204` | "The party enters during the next beat." |
| `index.html:296` | "...One beat is six in-game minutes." |
| `screen_actions.js` | "Chosen for the next beat" and a header comment. |
| `shell.js:367` | "The next beat waits until you answer." |
| `shell.js:125`, `index.html:599-610` | "Advance a beat", auto-advance, cadence seconds. World mode only (hidden in adventure, `shell.js:38-43`). |
| `screen_class.js` | Hunt offer "holds your character a beat". |
| `content/help.yaml` id `beat` | Glossary entry "Time and beats". |
| `core.js` `clockParts` | Hard-codes 240 beats a day and 6 minutes a beat (the server also sends `minutes_per_beat`). |

Already fine: `WG.minutesText` and `costs.duration_label` show minutes and hours. The studio (designer tool) may keep beats and real time; only the player page changes.

## (b) What costs time today

Beat = 6 min. `costs.DEFAULT_BEATS = 1` for any action without a `time:` entry.

- **Free (pure reads):** looking, talking menus, browsing, opening any screen.
- **Instant (`time: {kind: instant}`, run at once at the current beat, capped by `MAX_INSTANTS_PER_BEAT`):** 24 actions: ask_about, ask_along, ask_rumours, buy_camp_kit, buy_essence, buy_field_guide, buy_map, buy_potion, buy_supplies, collect_gear, commission_enchant, commission_enhance, drink_potion, equip_piece, part_ways, read_lore, read_notice_board, sell_at_guild, sell_at_market, sell_held, sign_on_guild, stow_piece, trade_grain, trade_iron.
- **Timed, set by config:** hunt_wild 20 beats (2 h), learn_class 120 (12 h), pray 20 (2 h), rest_at_guild 12 (1 h 12 min), rest_at_inn 10 (1 h), treat_wounds 6 (36 min), work 40 (4 h).
- **Timed by default (1 beat):** 235 more of the 266 actions, mostly CPU-world actions. The player-visible one that is wrong: `arm_up` ("Take up arms from the ground") costs a beat and should be instant.
- **Travel:** walking inside a settlement is 1 / 2 / 3 beats (village / town / city, `travel.walk_beats`) plus 1 for a visit; crossing a zone is `beats_per_zone` (plains 10, river 15, forest 15, hills 20, marsh 25, mountains 30).
- **Dungeon:** the whole run resolves inside one beat (6 min). The walk to the mouth is separate. This is the biggest mismatch with "actions have durations".
- Elder-hunt "press on" holds one beat. Instants are refused while busy (shift, asleep, trip), logged off, or in a fight or run.

## (c) What Next beat, wait, rest and fast-forward do now

- **Next beat** (`POST /api/session/advance`): World mode only. In adventure mode `advance` raises `WorldWaits`.
- **Timed choices and waits** (`session.skip`): runs one beat at a time until a stop reason. The page (`WG.runTimed`, `screen_location.js`) loops in 40-beat chunks with a "Stop after this stretch" button.
- **Wait presets** (`playerview._waits`): "until morning", "until the <place> opens", "until <name> arrives". All hour-based. There is no "1 hour" and no "until healed".
- **Rest window** (`screen_rest.js`, `rest.py`): inn 1 h, guild 1 h 12 min, treat wounds 36 min, sleep rows. No free rest (sit by the fire); SERVICES_G4 leaves it to G9.
- **`fast_forward(amount, unit)`**: studio and world tool. Records nothing per beat, trims logs with `retention.trim`. Not a player tool today.
- **Stops that exist:** done, elapsed, attacked (raid, crime, encounter, trap, wild, battle, echo naming the character), hurt (HP or harm changed), met (a new name; not while asleep or going to bed), dungeon (a new enterable dungeon, checked every action tick), prompt, seat (fight or dungeon room waiting), fallen, limit (`SKIP_LIMIT_DAYS = 2`), waiting (another seat deciding).
- **Not verified, believed gaps (no stop reason in `skip`):** a levy arriving, a class offer or hunt offer, hunger or famine, a shop closing while you wait on a transaction, a companion arriving or leaving, a goal or quest completing. To confirm when building.
- **Known "Loading" stall** (GAME_PLAN:346): the studio stops answering during long batches, so the page sticks on "Loading". Likely causes: the session lock held for a whole 40-beat chunk, and `dungeon_options` per action tick. This is a G9 item (W8).
- **Fast-forward rumour trim** (GAME_PLAN:324, G7 note): the fast-forward trim at 240 beats can drop minor wild rumours older than a day; "one-line fix if wanted". It is in the notes, not as a code TODO (grep found none). Belongs in G9 as a small fix; `_daily_trim` in adventure play keeps events for the 4-day news window.

## (d) Proposal

### Duration table (config)

New `time.durations` in `content/config.yaml`; `costs.time_of` reads it first, then the action's own `time:`. Values in beats (6 min). Existing config keys stay and are read from here; none are lost.

| Action class | Duration |
|---|---|
| look, talk, browse, open a menu or screen | 0 (read only) |
| instant list (buy, sell, equip, stow, drink, ask, read, sign on...) | 0, at the current beat |
| `arm_up` | 0 (move to instant list) |
| ask for a rumour or news | 0 (instant), unchanged |
| walk inside a settlement | village 1, town 2, city 3 (unchanged) |
| zone crossing | per zone (unchanged) |
| craft or commission pick-up | unchanged |
| rest an hour (new free rest) | 10 |
| rest at inn / guild | 10 / 12 (unchanged) |
| treat wounds | 6 |
| pray | 20 |
| hunt wild | 20 |
| work shift | 40 |
| learn class | 120 |
| dungeon run | 3 beats per room, minimum 6 (proposed; decision needed) |
| any other action | 1 (default) |

The dungeon line is the one real change to a player-visible duration. It makes a run cost its length, and it is the only line that moves a digest (see (e)).

### Wait and Rest until UI

One "Wait" button (replacing "Next beat" and "Or let time pass") opens a small picker, and the Rest window gains "Rest until".

- **Wait:** 1 hour (10 beats), 3 hours, until morning, until noon, until evening, until the <place> opens, until <name> arrives, and "Other": hours and minutes (steppers, 5 minute steps).
- **Rest until:** until healed (HP and harm), until fully rested, until morning. Rows for places that take you in (inn, guild, camp). A free rest outdoors is slower than a bed: the bed rows keep their current gain per hour, "rest in the open" has a lower rate (config: `rest.open_rate`, proposed 0.5).
- Every row shows its length ("1 h", "until 07:00, 9 h 12 min"), the cost if any, and why it is refused if unavailable. This reuses `costs.duration_label` and `refusals.py`.
- The running state is "Waiting until 13:06" with the existing "Stop after this stretch". On mobile the picker is a bottom sheet with 44 px rows.

### Stop rules for fast-forward and waits

Keep every existing stop. Add: levy arrives (prompt), class or hunt offer appears, hungry or starving, a place you are waiting for opens or closes, a companion joins or leaves, a goal or quest completes, and "until healed" stops when healed or when a rest would stop helping. Rule: anything that needs the player's answer, or that changes what they can do, stops the wait. Passive news (a rumour, a name met while asleep) does not.

The stop message says what stopped it in plain words and the new clock time. Chunks stay 40 beats, but the server should release the session lock between beats (the Loading stall).

### Page changes

Remove beat and real-time language from every row in (a): clock box shows "Day N, HH:MM" only; log header "Day N, HH:MM: for your character"; copy says "soon" or a duration; help entry `beat` becomes "Time" (the clock, durations, waiting). Server still sends `minutes_per_beat`; `clockParts` reads it instead of hard-coded 240 and 6. World-mode controls stay for the designer, behind the mode switch.

## (e) Determinism, digests and risks

- Page text, help text, labels and presets change no digest.
- New player-only durations (rest an hour, Wait presets, `arm_up` instant) run in `skip`/`interact` and do not touch the NPC path (`run_cycle`). The pinned digests (30-cycle `e49d315290805e39`, age `017ccc5493995150`) should hold. I will check them as the first step of the build.
- Moving the dungeon run from 1 beat to a per-room duration changes the scripted dungeon digest (`32c64b604f6e3360`) and shifts when NPCs act during a run. This needs a re-pin (PyPy and CPython agree today). It is the only digest-moving change; I will isolate it in its own step so it can be taken or dropped.
- Defaults changes (any `time.durations` value differing from today) would move digests; the table above equals today's values except dungeon and `arm_up`.
- Saves: new config keys need defaults so old saves load. `instant_log` and `inputlog.replay` must replay the new instants; add a replay test.

Risks:
1. **Free-action farming:** more instants means more ways to act without time. The `MAX_INSTANTS_PER_BEAT` cap stays; "rest in the open" must be slower than a bed so it is not a free heal.
2. **Interrupt tuning:** more stop reasons can make waits feel fussy (stopped by every rumour) or the opposite. Start with the list above and play it.
3. **Multi-seat time:** with several players the wait stops for whoever decides; TOWN_AND_TIME leaves this unresolved. Waits stay per-seat with the existing "waiting" reason.
4. **Trim vs `instant_log`:** `retention.trim` and `_daily_trim` must keep instants for the replay window; also covers the rumour-trim fix.
5. **Hard-coded 240 and 6** in page JS: read from the server so a config change cannot desync the clock.
6. **Loading stall:** the cause is a guess until profiled; I would profile one 40-beat chunk first.
7. **Longer dungeons:** a 3-beat-per-room run keeps NPC food, shifts and levies running for an hour or more; check this against 100-day bar runs (they should move only by noise).

## Decisions needed from Daryl

1. Dungeon runs cost time per room (3 beats a room, min 6), or stay at one beat?
2. A free "rest in the open" at half rate, or only paid beds?
3. Wait presets as listed (1 h, 3 h, morning, noon, evening, place opens, person arrives, custom)?
4. Is the "Wait" picker one button replacing both "Next beat" and "Or let time pass"?
5. Should anything on the stop list (levy, offers, hunger, closing, companions, goals) not stop a wait?

## Build order once approved

1. Page text pass (a), `clockParts` from the server, help entry. No engine change.
2. `time.durations` table and `arm_up` instant; tests for each class.
3. Wait picker, Rest until, free rest, presets.
4. New stop reasons with tests; session lock released per beat; profile the Loading stall.
5. Dungeon per-room time (separate step, re-pin the digest).
6. Rumour trim fix.

## Built (2026-12-12)

Daryl's decisions: dungeons are a separate instance; free rest in the open at half rate; Wait presets; one Wait button replacing "Next beat" and "Or let time pass"; every stop reason except a place opening or closing.

### What was built

- **`time.durations` table** (`content/config.yaml`) at today's values: default 1, hunt_wild 20, learn_class 120, pray 20, rest_at_guild 12, rest_at_inn 10, rest_open 10, treat_wounds 6, work 40. The old per-system keys are gone; `costs.durations` and `costs.beats_of` read the table and `time_problems` validates it. `arm_up` is now instant.
- **Wait**: presets (1 hour, 3 hours, until morning, noon, evening, until a place opens, until a person arrives, custom) built in `playerview`, shown in a new Wait window (`screen_wait.js`). One Wait button replaces "Next beat" and "Or let time pass"; "Advance a beat" stays in World mode only. Presets live under the `wait:` block in config.
- **Rest in the open**: a new player-only `rest_open` action, free, half the bed rate (`location.rest_open.share: 0.5`), 10 beats an hour, refused when busy, logged off or already rested. The Rest window gets "Rest until healed / rested / morning" (`rest.until_rows`, `screen_rest.js`).
- **Stop reasons** (in `session.skip`, via `_needs_them`): class or hunt offer, hungry, levy paid, companion joined, left or caught up, goal changed. A place opening or closing is not a stop; the "until a place opens" preset covers it. The page treats these as calm stops (toast, no error).
- **Dungeon instance** (`src/worldgod/instance.py`): `enter` and `leave`, with `note_room`, `inside` and `view`. `leave` raises `InstanceBroken` if the world clock moved or a held party field (region, sleep, shift, trip, hunger) changed. `session` refuses interact, queue_action, set_party, queue_move and queue_sleep for a character inside ("the world waits outside until you come out"). The page header shows "WORLD WAITS" and "Inside <dungeon> - room N of M".
- **Page text**: every beat and real-time line from audit (a) fixed; the clock shows "Day N, HH:MM" only; `clockParts` reads `state.clock` (beats_per_day, minutes_per_beat) instead of a hard-coded 240 and 6; help entry `beat` is now "Time".
- **Rumour trim fix**: `session.news_policy` gives the fast-forward trim the same 4-day news window as the daily trim. A 4-day fast-forward took 52.7 s against 54.9 s before (no slowdown) and kept 56,409 events instead of 13,989.
- **Loading stall**: root cause found and fixed (below).

### Finding: the instance equals today's behaviour

A dungeon run was already outside world time: `expedition.run` blocks the sim thread inside one stage of one beat, so no NPC acts, nobody eats, no levy or world event touches the party while it runs. Nothing needed to move. The work was making that explicit (`instance.py`), guarding it, testing it, and removing any page copy that implied world time passes inside. The one beat charged at entry is kept: removing it would change cycle semantics and the digests.

### Digests

No digest moved. The 30-cycle playtest is `e49d315290805e39`, the age digest is `017ccc5493995150` and the scripted dungeon digest is `32c64b604f6e3360`, all as pinned (`test_determinism_pypy` passes). Reasons: `rest_open` is player-only (CPU agents cannot pick it), the new durations equal the old values, `arm_up` is a player-menu action only, and the instance adds no key or record to world state or the expedition record. The per-room dungeon time proposed in the plan (the only digest-moving step) was dropped by Daryl's decision.

### The Loading stall

Reads made while a beat runs could raise `RuntimeError: dictionary changed size during iteration` (reproduced at `gear.py:350` through `world.memo`). The studio then dropped the connection without answering, and the page's single-try `refresh` showed a dead game. Fix: `studio.Handler.do_GET` retries up to `READ_TRIES` (4) on that error, and the page's `refresh` retries 3 times. Lock and GIL starvation was ruled out: read latency during long batches was at most about 0.5 s. A test with a skip running under a hammering reader failed twice with `READ_TRIES=1` and passes with the fix.

### Tests

`tests/test_time_g9.py` (25 tests): durations table, `arm_up` instant, table validation, open rest and its refusals, CPU never rests, `until_rows`, Wait presets and clock state, each stop reason run for real (class offer, hunt elder, hungry, levy, companion join, leave and catch-up, goal change), a sleeper keeping the night, a place opening not stopping, the instance (enter and leave checks, a real dungeon run with the world cycle unchanged inside, guards, no world events, no trace afterwards), the news-window trim, and the read retry (unit and over HTTP). Existing tests moved to `costs.beats_of`. Pages checked with Playwright at 1280 and 375: no console or page errors, no overflow, Wait window, custom wait, Rest until healed, a real class offer stopping "Until evening", the dungeon header.

### Remaining risks

- Hungry and levy stops are verified at the engine level only, not on the page (the page path is shared with the verified offer stop).
- Stop tuning is a guess until played: a wait may feel fussy or too quiet.
- Multi-seat waits stay per-seat.

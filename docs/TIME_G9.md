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
- **Dungeon instance** (`src/worldgod/instance.py`): rebuilt after the first cut, see "The dungeon instance" below.
- **Page text**: every beat and real-time line from audit (a) fixed; the clock shows "Day N, HH:MM" only; `clockParts` reads `state.clock` (beats_per_day, minutes_per_beat) instead of a hard-coded 240 and 6; help entry `beat` is now "Time".
- **Rumour trim fix**: `session.news_policy` gives the fast-forward trim the same 4-day news window as the daily trim. A 4-day fast-forward took 52.7 s against 54.9 s before (no slowdown) and kept 56,409 events instead of 13,989.
- **Loading stall**: root cause found and fixed (below).

### The dungeon instance (Daryl's correction: the world does not pause)

The first cut paused the world during a run. Daryl's correction: the outside world keeps running without the party in it, and the party is put back into the world at the current world time when it comes out.

- **Going in** (`instance.send`): each member gets `person.away = <dungeon id>`, the dungeon gets `occupied_by = <party id>`, and a record goes into `world.settings["instances"][party_id]` with the members, `entered`, `return_at`, the room count, a snapshot (`held`) of the fields the world must not touch, and the payload (player: person and choices; guild: guild). `dungeon.last_entered` is set. The run itself is not played yet.
- **How long** (`dungeons.time` in `content/config.yaml`): `beats_per_room: 3`, `min_beats: 6`. A run lasts `max(6, 3 * rooms)` beats (a two-room run is 36 minutes). Validated in `content.py`.
- **Away means absent**: every sim loop that reads people skips `person.away`: hunger, levies, rent, wages and public spending (`treasury`), mana and wound recovery, passives, power drift, CPU decisions (`cycle._choose_all`), action targets (`_apply_action` and `rules.requirements_met` both refuse an away actor or target), `locations.place_index` and `settle`, `knowledge.known_people`, `people` (shown as "away in <dungeon>", no "Look for" step), party invites (`party.problem`), recruiting, `playerchar.untouchable`, `dungeon_ops` (an occupied dungeon neither expires nor regrows) and the journal ("In a dungeon").
- **Occupied**: `refusals.enter_refusal` and `dungeon_choices.enter_dungeon` refuse with "another party is inside it right now". `session.dungeon_options` marks it `taken` and gives each dungeon an "about N inside" time; the dungeon window and the Main card say so. CPU guild parties (`adventuring._choose_party`) skip occupied dungeons.
- **Coming out** (`instance.come_back`, first thing in the "Adventurers and wild creatures" stage, every beat): for each record due, `arrive` compares the snapshot to the members now; any field the world changed is reported as an "invariant" event (not raised), then the run is played (`expedition.run`, rng seeded from the entry) and its result is applied at that beat: dungeon status (cleared, boss down, regrow), loot, XP, coin, deaths, rank clears, the hold release, the expedition record, stash and training for guilds. `instance.leave` clears the flags and the record. A death inside is applied on exit, then the party is back in the world at the current world time.
- **Player**: the seat skips until the party is out. While inside the header shows "Inside <dungeon> - room N of M", the clock shows "Away", and the goal button is "Carry on". Wait, queue and party changes are refused ("you are inside a dungeon: you can choose again when you come out"). A skip that ends on the exit gives the stop "done" with "You are out of the dungeon." The run card gets a "While you were away" section: the time that passed (with start and end clock) and up to four lines of news from the lore news kinds plus other parties' dungeon clears (or "Nothing of note happened."). The player's hold timer is released at entry (`reservations.release`).
- **Saves**: the away flags, `occupied_by` and the record are plain world state, so a save made mid-run loads still away, and the run comes out at the same beat (tests: `saves.save/load` and `session.save_slot/load_slot`).
- **Multi-seat**: only the seat whose character is away is held; the others carry on, and the skip loop does not evaluate stop reasons for an away seat.
- **Empirical check that the world does not touch them**: `away1.py` and `away2.py` (scratchpad) ran guild runs and a forced 520-beat absence over two slow ticks: no member field changed, no event named a member, no `unfed` entry, no invariant event. This found two leaks (power drift in `balance.update_balance`, and `locations.settle` placing an away person), both fixed.

### Digests

- The 30-beat age digest is unchanged: `017ccc5493995150`.
- The 30-cycle playtest is unchanged: `e49d315290805e39` (no dungeon run completes inside it).
- The scripted dungeon moved: `32c64b604f6e3360` to `36711680a45bd527` (outcome still "cleared"; also reproduced on CPython). Reason: the run now takes world time and its result lands at the exit beat (792 entry, 802 exit) instead of the entry beat, so the expedition record, its beat and everything the world did in between moved. Re-pinned in `tests/test_determinism_pypy.py` with that reason in the comment.

### The 100-day bar, before and after

`tests/balance/harness.py --days 100` on seeds alpha, beta and gamma, same code except the instance change (population at day 100, deaths, famine events, crown treasury mean, brood treasury):

| Seed | Population | Deaths | Famine events | Crown treasury mean | Brood treasury |
|---|---|---|---|---|---|
| alpha | 530 to 531 | 948 to 950 | 399 to 399 | 2969 to 2969 | 30 to 30 |
| beta | 573 to 541 | 1004 to 979 | 400 to 400 | 2901 to 2900 | 36 to 36 |
| gamma | 549 to 533 | 995 to 974 | 399 to 399 | 2916 to 2910 | 31 to 31 |

Famine and treasuries do not move. Population and deaths move on beta and gamma (largest day-by-day gap 43 and 23 people) because CPU parties that are away are no longer acted on by the world for the run's duration and their results land later, which changes the history from the first run on (a different path, not a visible change of rate; I did not trace which individual events differ). The earlier steps of this project moved the bar by similar amounts (for example 527 to 580 in `docs/COMBAT_FEEL.md`). No seed shows a trend (alpha is flat, beta and gamma are about 5 percent lower with fewer deaths).

CPU dungeon runs over the same 100 days (`s6_tally`; every CPU party is rank F in that window): alpha 12 to 16 runs (all cleared), beta 16 to 16, gamma 18 to 18; no deaths in any run before or after. Alpha has four more runs in the window; I did not trace why. A run keeps a party away 6 to 9 beats against 240 a day, so the absence itself is small.

### The Loading stall

Reads made while a beat runs could raise `RuntimeError: dictionary changed size during iteration` (reproduced at `gear.py:350` through `world.memo`). The studio then dropped the connection without answering, and the page's single-try `refresh` showed a dead game. First fix (superseded): `studio.Handler.do_GET` retried up to `READ_TRIES` (4) on that error. **Root fix (worldsync.py):** a page read now takes the world lock, which a beat (and every request that changes the world: `session._held()`) holds while it runs, so a read waits for the beat in hand (milliseconds) and never sees the world half done; the retry in `do_GET` is gone. The lock is fair (a skip cannot take beat after beat ahead of a waiting read) and is parked while a fight or dungeon room waits for the player (`seat._wait`), so reads are answered during the wait while a change to the world still waits on `session._lock`. The progress poll is read without the lock, by design. The page's `refresh` still retries 3 times (it also covers a dropped connection or a 503 "world busy"). Lock and GIL starvation was ruled out: read latency during long batches was at most about 0.5 s. A test with a skip running under a hammering reader failed twice with `READ_TRIES=1` and passes with the fix.

### Tests

`tests/test_time_g9.py` (25 tests): durations table, `arm_up` instant, table validation, open rest and its refusals, CPU never rests, `until_rows`, Wait presets and clock state, each stop reason run for real (class offer, hunt elder, hungry, levy, companion join, leave and catch-up, goal change), a sleeper keeping the night, a place opening not stopping, the news-window trim, and the read retry (unit and over HTTP). Existing tests moved to `costs.beats_of`. `tests/test_instance_g9.py` (new, 15 tests) covers the instance: going in marks away and occupied, minimum duration, the world running over a window that includes a slow tick with nothing touching the members, away refusals, no CPU decisions for away people, a guild party away and back, an occupied dungeon neither expiring nor regrowing, a death inside applied on exit, saves mid-away (world and session), the player's run with news, the dungeon shown as taken, an away companion, and a two-seat game with one seat away. `tests/instance_helpers.py` gives the older dungeon tests `enter_and_come_out`. Pages checked with Playwright at 1280 and 375: no console or page errors, no overflow, Wait window, custom wait, Rest until healed, a real class offer stopping "Until evening", the dungeon header.

### Full suite

PyPy, all tests: 2026 passed, 27 skipped, 2 failed on the first run. Both failures were exact-shape asserts on `combat_view` (it now carries `"instance"`); the tests were updated and pass. `RUN_SLOW` determinism pins pass (age and playtest unchanged, dungeon re-pinned; the dungeon digest also reproduces on CPython). Pages checked with Playwright at 1280 and 375: enter, play the rooms, header "Inside Spider Hollows - room N of M" with the clock "Away", outro, run card with "While you were away", log "You are out of the dungeon.", dungeon gone from the board; no console or page errors, no overflow.

### Remaining risks

- The "news" lines in "While you were away" are tested at engine level only; on the page a run only shows "Nothing of note happened" because nothing newsworthy fits in 36 minutes at the start of a game.
- A page-level load of a save made mid-run and the "Carry on" button are tested through the session, not on the page.
- The bar moved on beta and gamma (population down about 5 percent, deaths down about 2 percent); it is a different history, not a traced cause.

- Hungry and levy stops are verified at the engine level only, not on the page (the page path is shared with the verified offer stop).
- Stop tuning is a guess until played: a wait may feel fussy or too quiet.
- Multi-seat waits stay per-seat.

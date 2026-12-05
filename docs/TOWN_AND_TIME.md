# Town navigation and time: proposal (G7, G8, G9)

Status: proposal by Dracene, 2026-12-04, for Daryl to approve. It's based on Daryl's first play of the smithy errand
and Lumi's audit of it.

## What's wrong today

- **Finding things is hard.**
  - A town shows a flat list of about 20 places, sorted by distance, with no search. Open and closed places are mixed
    together.
  - The people at a place are listed below the whole list, often off-screen.
- **It isn't clear what you can do.**
  - A place's services are subtitle text behind a "Services" or "Talk" button.
  - Odd jobs are offered only in a separate Actions window, labelled as a past-tense log line ("took odd jobs for…").
- **Refusals are dead ends.** "Improve gear: cannot afford the attempt" doesn't give the price (100), what you have (10),
  or how to earn the rest.
- **The beat governs everything.** Each choice waits for the next beat and costs 6 minutes, even looking, talking or
  buying. Walking to a place in the same town costs 3 beats, so three things at the smithy take at least three beats.

## 1. Time: quick interactions are free, only real activity moves the clock

Every interaction falls into one of two kinds, and each button shows its cost.

| Kind | Examples | What happens |
|---|---|---|
| **Instant** | look around, open a place, talk, ask about services and prices, inspect a person or an item, buy, sell, commission, collect, pay, equip, every menu | Resolves at once, inside the current beat. No beat is spent and the world does not move. You can do as many as you like. |
| **Timed** | walk to a place (minutes), take a shift (4 h), train, craft, rest, sleep, wait, travel, fight | The button shows the time ("Take odd jobs · 4 h · about 20 coin"). Choosing it runs the world forward by exactly that long, as a time skip that stops for anything that needs you. |

- **The world waits for the player in adventure mode.** No time passes unless you choose something timed, or choose
  Wait.
  - "Advance a beat" and auto-advance become World-mode (designer) tools.
  - With the world waiting, a player can't sit idle and become a stand-in, so that rule only applies to logged-off
    characters.
- **Determinism.** Instant interactions go into the input log, each with its beat and its order within that beat, so a
  replay applies them identically. CPU characters keep the beat as it is today.
- **Walking within a town** costs real minutes, shown on the button: about 6 to 18 minutes, not 3 whole beats.

## 2. The town screen: find what you need

- **Places are grouped by purpose:**
  - Craft and trade: smithy, workshop, market.
  - Work.
  - Learn: trainers' hall.
  - Rest: inn, home.
  - Civic.
- **Open places come first in each group.** A closed place is greyed out with "opens 08:00" and has a button to wait
  until then.
- **A search box filters places, people and services as you type.** Typing "gear" finds "Improve gear → Smithy, Carys
  Hemford, 6 min walk".
- **"Where can I…?" quick links** for the common needs: improve gear, earn coin, sleep, train, heal. Each one says where
  to go, how far it is, and whether the place is open.
- **On a phone,** the groups fold and the search stays at the top.

## 3. The place screen: one list of what you can do here

Inside a place, the screen shows:
1. A header with the place's name, its hours and who's here.
2. A list of **things you can do here**, as verb buttons, each showing its cost and time:
   - "Improve gear (+0 → +1) · 100 coin · ready in about 3 h"
   - "Take odd jobs · 4 h · about 20 coin"
   - "Talk to Carys Hemford"
3. Actions you can't take yet stay in the list, greyed out with **why and what to do next**: "You have 10 of 100 coin.
   Earn it here: take odd jobs (4 h, about 20 coin)."
   - The next step is a button when it's possible.
   - Every refusal follows the same pattern: what's missing, then how to get it. The engine supplies both, so the page
     never guesses.

Actions that belong to a place (work, services, commissions) move out of the Actions window into that place. The
Actions window keeps only what you can do anywhere, such as extort.

## Build order

| Step | What | Who |
|---|---|---|
| T0 | Quick fixes: names in the goal bar instead of ids, a busy state ("Working at the smithy until 12:30"), no time controls before a character exists | Lumi, done |
| T1 | Engine: every action's refusal carries `missing` and `next_step`, every action carries its `duration` and `cost`, and services list their price | Thane |
| T2 | Mockups of the town and place screens in direction C. **Approved by Daryl 2026-12-04** (https://claude.ai/artifact/Beu29Yv1a4dVczwZRiv1NG). Changes for the build: the goal bar's amber frame about 6 to 8 px, half the mockup's first version; the focus ring blue (`--accent`), not amber, also in player.css | Lumi, done |
| T3 | Engine: the instant and timed split, the world waiting in adventure mode, the input log with ordering inside a beat, walking time in minutes. Determinism digests checked; non-player digests must not move. | Thane |
| T4 | Build the town and place screens from the approved mockups | Lumi |
| T5 | Daryl replays the errand | Daryl |
| T6 | **Main screen** (Daryl, 2026-12-04; mockup approved, https://claude.ai/artifact/SmbqS6SsBkj9JRoyYb7RPD): the default adventure view, with everything used most in one place. In order: status (HP and mana, XP and XP to the next level, level, class, rank, coin), where you are, what you can do here, nearby places in this town, travel to other zones. The detailed windows stay in the menu bar. Mockup first, then build. | Lumi |

## Decisions (Daryl, 2026-12-04)

1. **The world waits for the player in adventure mode.** Time moves only when the player chooses something timed, or
   Wait.
2. **Transactions are instant and free**: buy, sell, commission, collect and pay, like a shop counter.

T0 is done (Lumi): the goal bar shows names instead of ids and says when you're busy, and the time controls stay hidden
until a character exists.

## Appendix: engine plan for T1 and T3 (Thane, accepted by Dracene 2026-12-04)

Adventure mode has one seat for now; with two or more seats the world stays in World mode. How time works with several seats is a later question for Daryl.

Principle: everything new is additive and sits beside the current path (queue_* + advance + run_cycle). run_cycle's NPC path is not touched.

### Data (T1)
- actions.yaml: only non-default actions declare `time:`. Default is today's behaviour (timed, applied at the next beat).
  `time: {kind: instant}` for hand_over_gear (commission_enhance/enchant), collect_gear, pay/buy/sell, equip.
  `time: {kind: timed, beats: 40}` or `beats_from: location.work.shift_beats`; walking reads travel.walk_beats (1/2/3 beats by size).
- Cost is derived, not duplicated: one `costs.py::describe(world, content, person, action, target)` -> `{coin, earns, ready_in_beats}`
  from the existing sources (gear.enhancement price, work wage, requires.wealth_min, effects.wealth, gear.turnaround_beats).
  A flat `cost:` in yaml is allowed only for actions with no such source. A loader check (content.py) validates both keys.
- player_menu entries gain `time: {kind, beats, label}` ("4 h"), `cost: {...}`, and, when ineligible, `missing` + `next_step`:
  `missing: [{what: "coin"|"item"|"open"|"here", need, have, label}]`, `next_step: {label, action, target, to} | null`.
  `reason` stays (page compat). New `rules.refusal()` wraps requirements_met (kept as is) and adds missing/next_step:
  coin -> the work action if someone here is hiring, else where_to_find; closed -> wait until opening; elsewhere -> walk to the place.
- Service rows in playerview `here[].services[]` gain `price` and `time`, same describe().

### Engine (T3)
- Instant: `session.interact(player_id, action_id, target, choices)`. It checks the menu entry (kind instant, eligible), logs first, then
  `cycle.apply_instant()` calls the existing `_apply_action/_deliver/_collect` NOW, at world.cycle (the beat just run). No increment,
  no due clocks, no NPC decisions. RNG is its own keyed stream `Random(f"{seed}:{beat}:i{seq}")`, never the beat stream.
  Events carry the current beat; pending_xp is appended as now and granted on the next action tick. The 20-odd reads (look, talk,
  prices, inspect) already are pure view functions: no log, no state.
- Timed: choose = queue the intent as today (applied first thing in the next beat), then `session.skip(player_id, until)`
  loops `_run_one` until: the busy state ends (shift / asleep / trip / the requested wait), a pending prompt or a seat waiting
  (combat, room), or an interrupt (attacked, levied, hurt, robbed-attempt, a person met, a dungeon opening). Returns events + `stopped_because`.
  `advance(n)` stays untouched as the World-mode tool. The stop is derived from state, so replay needs no extra record.
- Log: world.input_log[cycle][player] stays (intents applied inside beat n; signature() unchanged). New `world.instant_log[beat]` = ordered
  list of `{seq, player_id, intent}` meaning "applied after run_cycle(beat), before run_cycle(beat+1)". seq is a world counter.
  `inputlog.replay()` per beat: run_cycle(n, intents_for(n)), then instants_for(n) by seq. A player's manual stop is an instant.
- World waits: `_state["mode"]` = "adventure" | "world". In adventure mode the server's auto-advance and the page's "advance a beat" are
  refused; only skip() (timed choice or Wait) moves time. World mode (designer, scripted playtests, fast_forward) is today's code.
  `_check_stand_ins`: in adventure mode the idle count is not run for an active seat (the world is not moving, so idle cannot accrue);
  it applies to logged-off characters only. One seat in v1; with 2+ seats a skip runs the shortest timed choice and others Wait that long (open question for Daryl).
- Walking: beats are 6 min, so 1/2/3 beats is 6/12/18 min. The button shows `time.label`; a finer unit is out of scope (one beat is the grain).

### Proof that non-player digests cannot move
- run_cycle is not edited (no player intents => no change). New code only runs from new session entry points and new World fields
  (`instant_log`, `instant_seq`) that no digest reads. Menu changes are additive reads.
- Tests: tests/test_determinism_pypy.py (30-beat `a67836ae03222574`) unchanged; a new test runs demo 30 beats with and without the new
  modules loaded and a hero present who only reads (look/talk/prices) and compares the full event stream and a world snapshot (identical);
  the 30-cycle and dungeon playtests keep `4e3a4128ab1b147e` / `e4ab02a417e052b9` (they use advance(); the dungeon one was re-recorded as `8bd3cffe4657aba4` on 2026-12-05, see PLAYABLE_PLAN.md). Replay test: a session with
  interleaved instants and skips replays to the same events, coin and ledger (`total_coin == minted - burned`). Menu-shape test over every action.

### Order (each slice ships and tests alone)
1. T1a: `refusal()` with missing/next_step for coin, closed, elsewhere, item; menu + services price. Pure read; tests per refusal kind.
2. T1b: `time:`/`cost:` declaration, costs.py, loader validation, menu `time`/`cost` fields (page can ignore them until T4).
3. T3a: `interact` + `apply_instant` + `instant_log` + `replay` for commission/collect/pay; digest and replay tests.
4. T3b: `skip()` with stop reasons for shift, sleep, trip, wait; walking label; interrupt tests (attacked mid-shift stops it).
5. T3c: adventure mode: world waits, advance refused, stand-in rule, server auto-advance gate; World-mode escape hatch kept.
6. T3d (optional): convert the scripted playtest to interact/skip and re-record its digests once, on purpose.

### Risks
- Free instants can be farmed: anything that grants XP, mints coin or beats a cooldown stays timed; buy/sell at one price cannot arbitrage; cap instants per beat (e.g. 200) against log bloat.
- Instants while busy (on shift, asleep, mid-trip): allow reads and payments only; refuse commission/collect there (same rule as _drop_for_workers).
- Instants and a queued timed intent in the same beat can conflict (spend the coin the queued action needs): re-validate the queued intent at its beat (already done by requirements_met).
- Interrupt list is a design call; too eager = unplayable skips, too lax = dying in your sleep. Start with the existing wake/attack hooks and tune.
- Multi-seat time is unresolved (above). retention.trim must keep instant_log as long as input_log. Saves (saves.py) need the new fields with defaults.
- Page contract (menu, services) changes are additive but Lumi's T4 must bind to `time`/`cost`/`missing`/`next_step`; document them in playerview's docstring.

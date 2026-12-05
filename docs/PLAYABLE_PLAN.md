# Making WorldGod playable: plan

Status: planned, not started. This is the plan for the next stage: a player controls a character in the simulated
world, advancing time with the studio's cadence (and an ADVANCE CYCLE button), with combat turns, town actions,
dungeons and a player page. Multiplayer comes after this stage, but nothing here should block it.

Read with: `docs/UI_DIRECTION.md`, `docs/PLAYER_HOOKS.md`, `docs/FAMILY_TREE_SAMPLES.md`,
`docs/SKILL_TREE_OPTIONS.md`, `docs/COMMANDS.md`.

## Decisions taken

| Question | Decision |
|---|---|
| Fresh characters or takeover of an NPC? | Both, in this stage. Fresh characters come first; takeover follows in the same milestone, because it needs the controlled-character model that fresh characters need anyway. |
| What happens while a player is in a menu? | The world pauses. The cadence clock waits and resumes at the next free moment. |
| Choices needed before the next cycle? | The player is prompted before the cycle runs. Nothing is decided for a player who has a required choice, unless the player has chosen to let the CPU pick. |
| Build for several players now? | Yes, in the shape of the data, not the UI. Every command and every logged choice carries a player id. There is no "the player" anywhere in the engine. |
| Dungeons in this stage? | Yes, all of them, including the missing hooks in `PLAYER_HOOKS.md`. |
| Where does the player play? | A separate player page on the same server, using the studio's session endpoints. The studio stays the designer's tool. |

## Principles

1. **The cycle stays the unit of time.** Menus and prompts happen between cycles. Combat is the one exception: a fight
   pauses the cycle until the player's turn is chosen (see M4).
2. **Every choice is logged.** Each cycle keeps the player choices that went into it, keyed by player id and cycle.
   The determinism check (`tests/test_determinism_pypy.py`) must still pass, and a saved run must replay exactly from
   its log.
3. **A controlled character is an NPC.** It has a `controlled_by` player id. The CPU decision loop skips it. Every
   system that reads `world.npcs` (battles, ranks, guards, population, the ledgers) then sees it with no special cases.
4. **No hidden auto-choices for a player.** Where `PLAYER_HOOKS.md` says "Auto", a player's character gets a prompt
   (or a visible default they can change). CPUs keep the auto choice.
5. **Save before you need it.** A save and load works before any player-facing feature depends on it.

## Milestones

Each milestone ends with: the full PyPy suite passing (no failures), the 30-cycle determinism digest updated on
purpose if it moved, and a short entry in this document saying what was done.

### M1: Controlled characters and the input log (engine, no UI)

- Add `controlled_by` to NPC; skip controlled NPCs in the CPU decision loop; check the ledgers count them.
- Add a per-cycle input log: the choices each player made for each cycle, saved on the world.
- Pass player choices into `run_cycle` by player id (the cycle already takes player intents).
- Save and load the whole world (history included) to a file under the project's `saves\` folder.
- Tests: a controlled character takes no CPU action; a replay from the input log reproduces the digest; a save loads
  to the same digest.

### M2: Session runtime (studio server)

- Run cycles in a worker thread. The session has three states: idle, running, waiting for a player.
- One command queue for cadence ticks, the ADVANCE CYCLE button and the player's choices.
- Pause and resume the cadence. Cadence ticks are skipped while a cycle is waiting for a player.
- Prompts: before a cycle runs, the session lists the choices that are required, and the cycle waits until they are
  answered (or the player picks "let the CPU choose" for that prompt).
- Keep the session keyed by player id from the start (a dict of players, even with one player).
- Tests: a cadence tick during a wait does nothing; a prompt blocks the cycle until answered; state transitions.

### M3: Characters and the town (first playable loop)

- Create a fresh character from the studio: pick a name, class and starting kit (uses `creation.build`), and place
  it in a region's settlement.
- Takeover: claim an existing NPC; abandon returns them to the CPU at the next cycle with their updated status.
  Log off and stand-in rules as in the earlier design notes (held characters cost nothing; the king's role passes
  to the queen).
- Death returns the player to character creation (an automatic abandon).
- The town action menu: the actions the character can take right now, filtered by location and requirements, using
  the same candidate list the CPUs score. The player's chosen action is queued for the next cycle.
- Choice hooks in town: choose the smith or enchanter, choose the gear to enhance or enchant, choose the enhancement
  or enchantment and essence grade, choose the trainer, choose a skill from the level-27 groups, and spell picks.
- Tests: creation places one controlled character; the menu lists only eligible actions; a prompted choice blocks the
  cycle until answered.

### M4: Combat turns

- Factor the controller out of `play_server.py` so the studio and the player page share it.
- A fight involving a controlled character pauses the cycle and asks for each turn (blow, ability and target, brace,
  retreat). Battles of war (`battle.py`) that involve a controlled character use the same turn fight.
- Missing hooks from `PLAYER_HOOKS.md`: drink a potion in a fight; retreat in a dungeon room.
- Tests: a fight with a player controller waits for each turn; the same seed and the same choices give the same
  result; retreat and potion choices are logged.

### M5: Dungeons

- Choose the dungeon and the party members (replaces the guild's automatic choice for a player's character).
- Keep or sell each piece of loot; open or skip each chest; use a camp kit or skip the safe room.
- A player's run pauses at each room that needs a choice, and resumes in the same cycle.
- Tests: each choice is logged; the loot ledger still balances; a skipped chest is not minted.

### M6: The player page

- A separate page on the studio server, built from the approved layout in `docs/UI_DIRECTION.md` (D1: the turn strip
  and stacked menus).
- Screens: the character sheet, the town menu, combat, the dungeon menu, prompts, the market, the log, and the
  cadence and ADVANCE CYCLE controls.
- Every screen works with a keyboard, has a visible focus, and fits a phone-width layout (per the design brief).
- Skill screen: built from the chosen skill-tree version (see the open decisions below).

### M7: Verification

- A headless browser check for the player page and the studio (Playwright, or Node with a browser), run by the
  test command or a separate command. Without it we're checking by hand.
- A scripted playtest: a fixed seed and a fixed list of choices, run to a fixed cycle, with the digest recorded.
- Update `docs/COMMANDS.md` and `docs/PLAYER_HOOKS.md` (mark each hook as built).

## Parallel tasks

Work that can go on at the same time, once its dependencies are done. Each task names an owner (the session
doing it) and what it depends on. Owners are a suggestion: Yanagi for engine work, Miyabi for content and design
docs, and the studio session for the server and page.

| ID | Task | Owner | Depends on | Can run alongside |
|---|---|---|---|---|
| T1 | Controlled-character flag and CPU skip (M1) | Yanagi | nothing | T2, T4, T9 |
| T2 | Per-cycle input log and cycle signature (M1) | Yanagi | nothing | T1, T4, T9 |
| T3 | World save and load to `saves\` (M1) | studio session | nothing | T1, T2, T9 |
| T4 | Worker thread, session states, cadence pause (M2) | studio session | nothing | T1, T2, T3 |
| T5 | Prompt queue and blocking before a cycle (M2) | studio session | T2, T4 | T6 |
| T6 | Player registry, keyed by player id (M2) | studio session | nothing | T1, T4 |
| T7 | Fresh character creation and placement (M3) | Yanagi | T1 | T8, T10 |
| T8 | Town action menu from the candidate list (M3) | Yanagi | T1 | T7, T10 |
| T9 | Skill-tree version decision and content (M6 prerequisite) | Miyabi | nothing | everything else |
| T10 | Choice hooks in town: smith, enchanter, gear, trainer, skill groups, spell picks (M3) | Yanagi | T5 | T7, T8 |
| T11 | Takeover, log-off, stand-in and death-as-abandon (M3) | Yanagi | T1, T7 | T10 |
| T12 | Shared controller extracted from `play_server.py` (M4) | studio session | nothing | T1, T2 |
| T13 | Combat turns for controlled characters (M4) | Yanagi | T1, T12 | T14 |
| T14 | Potion and retreat hooks (M4) | Yanagi | T13 | T15 |
| T15 | Dungeon party, loot, chest and camp choices (M5) | Yanagi | T5, T13 | T14 |
| T16 | Player page: shell, character sheet, town menu (M6) | studio session | T4, T8 | T9, T17 |
| T17 | Player page: combat screen (M6) | studio session | T12, T16 | T18 |
| T18 | Player page: dungeon and prompt screens (M6) | studio session | T15, T16 | T17 |
| T19 | Skill screen, built to the chosen tree (M6) | studio session | T9, T16 | T18 |
| T20 | Headless browser check (M7) | any | T16 | T21 |
| T21 | Scripted playtest and recorded digest (M7) | Miyabi | T5, T10, T13 | T20 |
| T22 | Docs: commands and the hooks list (M7) | Miyabi | each milestone | T20, T21 |

**Critical path:** T1 → T7/T8 → T10 → T13 → T15 → T18. Everything else can run beside it.

## Multiplayer readiness

These points keep the later multiplayer step small. They're checked in the milestones above, not added later.

- Every choice carries a player id, and the session holds a dict of players (T6).
- The input log is keyed by cycle and player id, so several players' choices can be merged in one cycle (T2).
- No engine code reads a single "player" from the session. The studio's controls send their player id.
- The prompt queue (T5) can hold prompts for several players at once.

## Open decisions

1. **Skill tree version (B or C, or the hybrid).** Needed before T19. Miyabi's samples in `FAMILY_TREE_SAMPLES.md`
   are for review. The spine-length and starting-pair questions are in that document.
2. **What "let the CPU choose" means for a prompt.** A per-prompt button, or a per-character setting? Needed for T5.
3. **Save file format.** Pickle is fine for local saves, but a format with a version number will be needed once
   saves can come from different builds. Decide before T3 is finished.

## Risks

- **Threading.** The cycle runs in a worker thread while the page asks for state. Shared data must be read and
  written under one lock, or the page can show a half-updated cycle.
- **Replays after changes.** Any change to the engine can change old logs. Keep the replay test on the current
  version only, and record a version in each save.
- **Scope.** This is a large stage. The first playable slice is M1 to M3 plus the combat turn from M4. Stop there
  and play it before starting dungeons.

## Status

Updated by the project lead. Uncommitted unless marked.

| Task | Owner | State |
|---|---|---|
| T1 controlled-character flag and CPU skip | Yanagi | done (uncommitted) |
| T2 per-cycle input log | Yanagi | done (uncommitted); replay order fix requested |
| T3 save and load (`saves.py`, `saves/` ignored) | studio session | done (uncommitted), 4 tests |
| T4 runner: lock, states, pause | studio session | done (uncommitted), server pause route |
| T5 prompt queue and blocking | studio session | done (uncommitted), page buttons, 2 tests |
| T6 player registry | studio session | done (uncommitted) |
| T7 fresh character creation | Yanagi | starting |
| T8 town action menu | Yanagi | starting |
| T9 skill-tree recommendation | Miyabi | with Daryl, awaiting decision |
| T10 to T15 | Yanagi | not started |
| T12 shared combat seat (`seat.py`) | studio session | done (uncommitted), combat tester uses it, 80 tests pass |
| T16 to T19 player page | studio session | waiting on T8 |
| T21, T22 | Miyabi | later |

Design rule added during M3: a town choice is made before the cycle and travels with the action as part of the
intent. Choices that can't be made up front are prompts, which block the cycle until answered.

## Scripted playtest record (T21)

- **Script:** `tests/playtest/scripted_playtest.py`
- **Recorded:** 2026-12-01
- **Seed:** `scripted-playtest`, 30 cycles, one player with the first class on the creation menu.
- **Digest:** `3ab1fc588e53b7aa` (the same on two runs)
- **Final state:** cycle 30, 662 people.
- **Dungeon step:** not reached in these 30 cycles (no dungeon was open to the character), so the enter step didn't run.
  A longer run, or a seed with an earlier dungeon, would exercise it.

The digest is printed, not asserted. A change that moves it is a change to look at.

## Dungeon run record (T21)

- **Script:** `tests/playtest/scripted_playtest.py dungeon demo 1500 <log file>`
- **Recorded:** 2026-12-02
- **Seed:** `demo`. Setup: the character starts in the capital and is moved to Lowmere, where a rank F dungeon appears
  early. The first combat-caste class on the creation menu. One companion (`commoner-lowmere-0-0`).
- **Entry:** beat 720, into `dungeon_god-1`.
- **Outcome:** cleared in two combat turns (one blow on `1-foe`). The run stops when the outcome is set, at beat 721.
  Last dungeon event: "Tess enters dungeon_god-1: cleared."
- **Digest:** `441fc203bbd732cd`, since the run record gained the per-room list (`rooms`, from the room choices). Two PyPy
  3.12 runs gave it, and the outcome, beats and turns are unchanged. With that list taken out of the run record, the same
  run hashes to `fe13afe4f9df827a`, the digest recorded before the room choices. (That earlier digest: two PyPy 3.12.15
  runs gave it at 34 s each, and a CPython 3.13 run gave it too, at 71 s; the CPython run is slower, and the cause is not
  checked. A rerun after the log-label fix gave the same digest again.)
- **Combat turns and room questions:** the run answers each seated combat turn and each room question through
  `session.combat_act`. Without answers, the cycle blocks at the first turn, which was the cause of earlier timeouts.

The 30-cycle digest above is unchanged. This digest covers the dungeon run only.

## Digests re-recorded for the location model (2026-12-04)

The scripted playtests moved on purpose when the location model's slice (G3) landed: a controlled character now
travels to a dungeon's mouth before entering, and is placed in the arrival square on creation.

- **30 cycles:** `ac580412e92ec9ce` (was `3ab1fc588e53b7aa`), the same on two PyPy runs.
- **Dungeon run** (`demo`, 1500 beats): `406a5f27b60b5f88` (was `441fc203bbd732cd`), the same on two runs. The
  character sets out at beat 720, enters at 756 and clears the dungeon.

The 30-beat determinism digest (`tests/test_determinism_pypy.py`) did not move: NPC behaviour is unchanged.

## Digests re-recorded for personal names and the starting kit (2026-12-04)

Generated people now have real, unique names (names.py, config.yaml `names:`), and a created character starts in the basic
kit of their class. Each digest was run twice on PyPy 3.12 and was the same both times.

- **30-beat determinism digest** (`tests/test_determinism_pypy.py`): `25c648555d1865b7` (was `bef946ad77e7e335`). Moved on
  purpose: events carry people's names.
- **30 cycles** (scripted playtest): `ac580412e92ec9ce`, unchanged (its digest covers the input log and the overview, not names or gear).
- **Dungeon run** (`demo`, 1500 beats): `d9edbc59346d2d58` (was `406a5f27b60b5f88`). The character still sets out at 720,
  enters at 756 and clears the dungeon; the digest moved with the names in its events.

## Odd jobs, and the errand end to end (2026-12-04)

A player's character earns the coin for a first enhance by taking odd jobs (`work` action, `work.py`, config `location.work`):
a four-hour shift for whoever runs the place (smithy, workshop, inn, market, fields, infirmary), inside an 08:00 to 18:00 day,
so two shifts a day. The wage is 20 coin at an average fit, up to 30% more or less by the stat that suits the place (STR at the
smithy, CHA at the inn), and is paid when the shift ends, from the employer's purse or, if they are short, the settlement's.
Nothing is minted. A first enhance (100 coin) took 3.5 in-game days in `tests/test_errand_slice.py` (6 shifts, wages 17.8 to
20.8, rent and tax included). A smith now works a player's commissioned piece 30 beats after taking it in (the CPU would
pick it only by chance), and a player sees "Levy collected: +X coin" when an extortion or plunder lands on the slow clock.
No digest moved: the 30-beat digest is still `25c648555d1865b7`, the 30-cycle playtest `ac580412e92ec9ce` and the dungeon
run `d9edbc59346d2d58`.

## Players safe from theft and upkeep; starting coin raised (2026-12-04)

Three temporary changes from Daryl. (1) NPCs never rob a player's character: the CPU no longer picks a shielded player as a
target of `steal`, `requirements_met` refuses it ("they are beyond a thief's reach"), and `apply_effects` moves nothing from a
shielded target to a non-shielded actor (players can still rob NPCs). (2) `location.player_upkeep: {rent: false, tax: false}`
in `content/config.yaml` exempts shielded players from the daily rent and the 5% holdings tax; food is still bought. Set either
to `true` to put it back. (3) `economy.starting_coin` raised from 10 to 50, because the world was deflating to nothing (demo,
30 days: total coin 5950 -> 1503 at day 14 -> 210 at day 30, with only 7 of 284 capital people holding any coin). At 25 it still
collapsed (35 of 360 hold coin at day 30); 50 is the smallest tested value that holds. `treasury_start` made no difference to the shape.

Digests re-recorded once on purpose (each run twice on PyPy 3.12, identical both times):

- **30-beat determinism digest** (`tests/test_determinism_pypy.py`): `a67836ae03222574` (was `25c648555d1865b7`).
- **30 cycles** (scripted playtest): `4e3a4128ab1b147e` (was `ac580412e92ec9ce`).
- **Dungeon run** (`demo`, 2000 beats): `e4ab02a417e052b9` (was `d9edbc59346d2d58`). Note: the character no longer enters a
  dungeon in this run. Oruun makes a rank F dungeon at the Capital at beat 720 and the capital guild party clears it in the same
  cycle (again at 1440), so the player has nothing to enter; the digest records that run, not a player clearing.
  **Re-recorded on purpose, 2026-12-05: `8bd3cffe4657aba4`** (run twice, identical). Since G3 the character enters the starter dungeon and a
  companion must stand with them, so the script (`run_to_dungeon`) now sends for the first companion who can come (`session.set_party`), waits
  for them, and enters with them: it clears the dungeon at beat 793 (entered at 792). The script's choices changed, so the digest could not stay
  `e4ab02a417e052b9`; the 30-cycle digest and the demo-age digest did not move.
